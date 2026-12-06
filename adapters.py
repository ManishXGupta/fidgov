"""Adoption adapters for the FirstSight prototype.

* load_rubric / save_rubric: the rubric lives in an editable JSON file owned by
  incident specialists and Legal, so thresholds change without a code release.
* to_otel: maps an evidence record to OpenTelemetry-compatible attributes so it can be
  sent to any observability back end (collector, SIEM, log store).
* to_openfeature: exports per-feature on/off state in the flagd JSON format used by
  OpenFeature providers, so an existing flag system enforces K1/K2 decisions.
* EVIDENCE_SCHEMA: JSON Schema of one evidence record, for auditors and integrators.
"""
import json
import fidgov

REQUIRED_CODE_KEYS = {'family', 'impact', 'hard', 'public'}

def save_rubric(path, rubric=None):
    with open(path, 'w') as f:
        json.dump(rubric or fidgov.RUBRIC, f, indent=2, sort_keys=True)

def load_rubric(path):
    """Validate and activate a rubric file. Raises ValueError on an invalid rubric."""
    with open(path) as f:
        r = json.load(f)
    for k in ('version', 'thresholds', 'actions', 'notify', 'codes', 'breaker'):
        if k not in r:
            raise ValueError('rubric missing ' + k)
    t = r['thresholds']
    if not (t['S1'] > t['S2'] > t['S3'] > 0):
        raise ValueError('thresholds must satisfy S1 > S2 > S3 > 0')
    for code, c in r['codes'].items():
        if set(c) != REQUIRED_CODE_KEYS:
            raise ValueError('code %s needs keys %s' % (code, sorted(REQUIRED_CODE_KEYS)))
        if c['hard'] not in (None, 'S1', 'S2', 'S3', 'S4'):
            raise ValueError('code %s has invalid hard rule' % code)
    fidgov.RUBRIC.clear(); fidgov.RUBRIC.update(r)
    return fidgov.rubric_hash()

def to_otel(ev):
    """OpenTelemetry-compatible attribute map for one evidence record (custom 'firstsight.' namespace)."""
    return {
        'firstsight.feature.id': ev['fid'], 'firstsight.product.id': ev['pid'],
        'firstsight.exception.code': ev['code'], 'firstsight.exception.family': ev['family'],
        'firstsight.severity': ev['sev'], 'firstsight.severity.score': ev['sigma'],
        'firstsight.action': ev['action'], 'firstsight.rubric.version': ev['rubric'],
        'firstsight.rubric.hash': ev['rubric_hash'], 'firstsight.evidence.hash': ev['hash'],
        'firstsight.user.ref': ev['user_ref'],          # pseudonymous reference, never raw identity
    }

def to_openfeature(registry):
    """Per-feature flag state in flagd JSON format (OpenFeature)."""
    flags = {}
    for fid, m in registry.features.items():
        variant = 'off' if not m['enabled'] else ('approval' if m['ail_effective'] != m['ail'] else 'on')
        flags[fid] = {'state': 'ENABLED', 'variants': {'on': 'on', 'approval': 'approval', 'off': 'off'},
                      'defaultVariant': variant}
    return {'flags': flags}

EVIDENCE_SCHEMA = {
    '$schema': 'https://json-schema.org/draft/2020-12/schema',
    'title': 'FirstSight evidence record',
    'type': 'object',
    'required': ['fid', 'pid', 'code', 'family', 'sev', 'sigma', 'action', 'rubric', 'rubric_hash',
                 'user_ref', 'prev_hash', 'hash'],
    'properties': {
        'fid': {'type': 'string', 'description': 'Feature ID of the AI method'},
        'pid': {'type': 'string', 'description': 'Product ID'},
        'code': {'type': 'string', 'description': 'Rubric exception code, e.g. PRIV-XUSER'},
        'family': {'enum': ['Privacy', 'Incident']},
        'sev': {'enum': ['S1', 'S2', 'S3', 'S4']},
        'sigma': {'type': 'number', 'description': 'Severity score'},
        'action': {'enum': ['LOG', 'K0_REVIEW', 'K1_STEP_DOWN', 'K2_DISABLE', 'OBSERVE']},
        'rubric': {'type': 'string', 'description': 'Rubric version applied'},
        'rubric_hash': {'type': 'string', 'description': 'Content hash of the rubric applied'},
        'user_ref': {'type': 'string', 'description': 'Salted pseudonymous user reference'},
        'prev_hash': {'type': 'string', 'description': 'Hash of the previous record (chain)'},
        'hash': {'type': 'string', 'description': 'SHA-256 of this record'},
    },
}

if __name__ == '__main__':
    import os
    os.makedirs('integrations', exist_ok=True)
    save_rubric('integrations/rubric.json')
    json.dump(EVIDENCE_SCHEMA, open('integrations/evidence_record.schema.json', 'w'), indent=2)
    snap = json.load(open('snapshot.json'))
    reg = fidgov.Registry()
    for fid, m in snap['features'].items():
        reg.register(fid, m['pid'], m['public_name'], m['ail'], m['tier'], m['owner_team'])
        reg.features[fid].update(enabled=m['enabled'], ail_effective=m['ail_effective'])
    json.dump(to_openfeature(reg), open('integrations/flags.flagd.json', 'w'), indent=2)
    print('wrote integrations/: rubric.json, evidence_record.schema.json, flags.flagd.json')
