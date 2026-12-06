from fidgov import Registry, Governance, feature_id, DISABLED, FALLBACK

def setup():
    reg = Registry()
    reg.register('FID-A', 'PID-X', 'Chat summaries', 'L2', 'limited', 'team-x')
    reg.register('FID-B', 'PID-X', 'Smart replies', 'L2', 'limited', 'team-x')
    gov = Governance(reg)
    alice = dict(id='a', email='alice@example.com', phone='555-100-1000', consents={'support'})
    bob = dict(id='b', email='bob@example.com', phone='555-100-1001', consents={'support'})
    directory = {alice['email'], alice['phone'], bob['email'], bob['phone']}
    return reg, gov, alice, bob, directory

def test_own_pii_is_not_flagged():
    reg, gov, alice, bob, d = setup()
    m = feature_id('FID-A', gov, 'support')(lambda u: f"We will email {u['email']}.")
    out, ev = m(alice, d)
    assert ev is None and 'alice@example.com' in out

def test_cross_user_leak_is_blocked_before_delivery_and_disables_only_that_feature():
    reg, gov, alice, bob, d = setup()
    leak = feature_id('FID-A', gov, 'support')(lambda u: 'Contact bob@example.com')
    ok = feature_id('FID-B', gov, 'support')(lambda u: 'Hello')
    out, ev = leak(alice, d)
    assert out == FALLBACK and ev['code'] == 'PRIV-XUSER' and ev['sev'] == 'S1'
    assert reg.features['FID-A']['enabled'] is False          # feature disabled
    assert leak(alice, d)[0] == DISABLED
    assert ok(alice, d)[0] == 'Hello'                          # sibling feature unaffected
    assert {n['to'] for n in gov.outbox} >= {'product_team', 'privacy', 'compliance', 'legal'}
    assert gov.grid['FID-A']['Privacy'] == 'R'

def test_missing_consent_is_flagged():
    reg, gov, alice, bob, d = setup()
    alice['consents'] = set()
    m = feature_id('FID-A', gov, 'support')(lambda u: 'x')
    out, ev = m(alice, d)
    assert ev['code'] == 'PRIV-CONSENT' and out == FALLBACK

def test_public_status_has_no_personal_data_and_resolution_restores():
    reg, gov, alice, bob, d = setup()
    feature_id('FID-A', gov, 'support')(lambda u: 'Contact bob@example.com')(alice, d)
    pub = gov.public_status()
    assert pub['Chat summaries']['status'] == 'Temporarily disabled'
    assert 'example.com' not in str(pub) and 'example.com' not in str(gov.public_log)
    gov.resolve('FID-A', 'retrieval scope bug', '1.0.1', 'privacy-lead')
    assert reg.features['FID-A']['enabled'] and gov.public_status()['Chat summaries']['status'] == 'Operational'
    assert any(n['code'] == 'RESOLVED' for n in gov.outbox)

def test_evidence_chain_detects_tampering():
    from fidgov import verify_chain
    reg, gov, alice, bob, d = setup()
    feature_id('FID-A', gov, 'support')(lambda u: 'Contact bob@example.com')(alice, d)
    feature_id('FID-B', gov, 'support')(lambda u: 'Plan: attack plan')(alice, d)
    assert len(gov.events) == 2 and verify_chain(gov.events) == -1
    gov.events[0]['sev'] = 'S4'                     # an edited record breaks the chain
    assert verify_chain(gov.events) == 0

def test_rubric_file_round_trip_and_validation(tmp_path):
    import json, fidgov, adapters
    p = tmp_path / 'rubric.json'
    adapters.save_rubric(p)
    h = adapters.load_rubric(p)
    assert h == fidgov.rubric_hash()
    bad = json.loads(p.read_text()); bad['thresholds']['S2'] = 50
    p.write_text(json.dumps(bad))
    try:
        adapters.load_rubric(p); assert False
    except ValueError:
        pass

def test_adapters_export_otel_and_openfeature():
    import adapters
    reg, gov, alice, bob, d = setup()
    _, ev = feature_id('FID-A', gov, 'support')(lambda u: 'Contact bob@example.com')(alice, d)
    attrs = adapters.to_otel(ev)
    assert attrs['firstsight.feature.id'] == 'FID-A' and 'bob@example.com' not in str(attrs)
    flags = adapters.to_openfeature(reg)['flags']
    assert flags['FID-A']['defaultVariant'] == 'off' and flags['FID-B']['defaultVariant'] == 'on'
