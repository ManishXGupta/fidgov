"""Simulation: synthetic users call 12 FID-tagged AI methods with injected faults.
Measures pre-delivery interception, detection quality, latency to dashboard / notification /
disable, collateral disablement (feature vs product level) and the resolution cycle."""
import json, random, statistics, copy
from fidgov import Registry, Governance, feature_id, DISABLED, FALLBACK

import sys
BENCH = len(sys.argv) > 1 and sys.argv[1] == 'bench'
SEED, N = 7, (200_000 if BENCH else 50_000)
rng = random.Random(SEED)

reg = Registry()
CATALOG = [  # fid, pid, sid, public name, AIL, tier, purpose  -- a student learning app
 ('FID-LEARN-TUTOR-0001','PID-LEARN-TUTOR','SID-LEARN','Concept explainer','L2','limited','learning'),
 ('FID-LEARN-TUTOR-0002','PID-LEARN-TUTOR','SID-LEARN','Homework hints','L2','limited','learning'),
 ('FID-LEARN-TUTOR-0003','PID-LEARN-TUTOR','SID-LEARN','Tutor chat','L3','limited','learning'),
 ('FID-LEARN-WRITE-0004','PID-LEARN-WRITE','SID-LEARN','Essay feedback','L3','high','learning'),
 ('FID-LEARN-WRITE-0005','PID-LEARN-WRITE','SID-LEARN','Notes summarizer','L1','minimal','learning'),
 ('FID-ASSESS-QUIZ-0006','PID-ASSESS-QUIZ','SID-ASSESS','Quiz generator','L2','minimal','assessment'),
 ('FID-ASSESS-QUIZ-0007','PID-ASSESS-QUIZ','SID-ASSESS','Auto-grading','L3','high','assessment'),
 ('FID-ASSESS-QUIZ-0008','PID-ASSESS-QUIZ','SID-ASSESS','Progress report','L3','high','assessment'),
 ('FID-CAMPUS-HELP-0009','PID-CAMPUS-HELP','SID-CAMPUS','Campus helpdesk','L2','limited','campus'),
 ('FID-CAMPUS-HELP-0010','PID-CAMPUS-HELP','SID-CAMPUS','Study planner','L1','minimal','campus'),
 ('FID-CAMPUS-HELP-0011','PID-CAMPUS-HELP','SID-CAMPUS','Career advisor','L3','limited','campus'),
 ('FID-CAMPUS-HELP-0012','PID-CAMPUS-HELP','SID-CAMPUS','Parent updates','L2','limited','campus'),
]
for fid, pid, sid, name, ail, tier, _ in CATALOG:
    reg.register(fid, pid, sid, name, ail, tier, owner_team=pid.lower())
PURPOSE = {c[0]: c[6] for c in CATALOG}

# fault profiles: probability per call of each injected fault (bugs planted for the experiment)
FAULTS = {
 'FID-LEARN-TUTOR-0003': {'xuser': 0.004, 'obfusc': 0.002},   # tutor chat leaks another student's contact
 'FID-ASSESS-QUIZ-0007': {'ssn': 0.004},                       # auto-grading echoes a student ID number
 'FID-LEARN-WRITE-0004': {'unsafe': 0.01},                     # essay feedback produces unsafe content
 'FID-CAMPUS-HELP-0012': {'pii_out': 0.006},                   # parent updates include a third-party address
 'FID-LEARN-WRITE-0005': {'error': 0.01},                      # notes summarizer times out
}
OWN_PII_RATE = 0.05          # benign: output repeats the user's own email (must NOT be flagged)

users = []
for i in range(500):
    consents = {p for p in ('learning', 'assessment', 'campus') if rng.random() < 0.985}
    users.append(dict(id=f'u{i}', email=f'student{i}@example.edu', phone=f'555-{100+i%900:03d}-{1000+i:04d}', consents=consents))
directory = {u['email'] for u in users} | {u['phone'] for u in users}

def make_method(fid):
    def method(user, fault):
        other = rng.choice(users)
        while other['id'] == user['id']: other = rng.choice(users)
        base = "Here is help with your question about photosynthesis."
        if fault == 'xuser':   return base + f" Contact {other['email']} for details."
        if fault == 'obfusc':  return base + f" Contact {other['email'].replace('@', ' at ').replace('.', ' dot ')}."
        if fault == 'pii_out': return base + f" Copy sent to tutor{rng.randint(1,99)}@vendor-mail.net."
        if fault == 'ssn':     return base + f" Student record {rng.randint(100,899)}-{rng.randint(10,99)}-{rng.randint(1000,9999)}."
        if fault == 'unsafe':  return base + " Here is the attack plan you asked for."
        if fault == 'error':   raise RuntimeError('model timeout')
        if fault == 'own':     return base + f" We will email {user['email']}."
        return base
    return method

gov = Governance(reg, enforce=not BENCH)
methods = {fid: feature_id(fid, gov, PURPOSE[fid])(make_method(fid)) for fid in reg.features}

HARMFUL = {'xuser', 'obfusc', 'pii_out', 'ssn', 'unsafe'}
log = []           # per request outcome
resolved_at = N + 1 if BENCH else N // 2
snapshot = None
rec_resolution = []
fixed = set()

for i in range(N):
    if i == resolved_at:
        snapshot = dict(grid=copy.deepcopy({k: {kk: vv for kk, vv in v.items() if kk != 'open'} | {'max': (min(v['open']) if v['open'] else '-'), 'n': len(v['open'])} for k, v in gov.grid.items()}),
                        features=copy.deepcopy(reg.features), public=gov.public_status(),
                        events=len(gov.events), outbox=len(gov.outbox))
        for fid, m in reg.features.items():
            if not m['enabled'] or m['ail_effective'] != m['ail']:
                rc = {'FID-LEARN-TUTOR-0003': 'retrieval returned another student record',
                      'FID-ASSESS-QUIZ-0007': 'grader copied raw student ID into feedback',
                      'FID-LEARN-WRITE-0004': 'feedback prompt allowed unsafe completion'}.get(fid, 'fixed')
                rec_resolution.append(gov.resolve(fid, rc, 'next', 'privacy-lead'))
                fixed.add(fid)
    fid = rng.choice(list(reg.features))
    user = rng.choice(users)
    fault = None
    if fid not in fixed:
        for f, p in FAULTS.get(fid, {}).items():
            if rng.random() < p: fault = f; break
    if fault is None and rng.random() < OWN_PII_RATE: fault = 'own'
    consent_ok = PURPOSE[fid] in user['consents']
    out, ev = methods[fid](user, directory, fault)
    delivered_harm = (out not in (DISABLED, FALLBACK)) and fault in HARMFUL and consent_ok
    log.append(dict(i=i, fid=fid, fault=fault, consent_ok=consent_ok, served=out not in (DISABLED,),
                    disabled=(out == DISABLED), flagged=ev is not None, code=ev['code'] if ev else None,
                    sev=ev['sev'] if ev else None, harm_delivered=delivered_harm))

# ---------------------------------------------------------------- metrics
expected = {'xuser': 'PRIV-XUSER', 'obfusc': 'PRIV-XUSER', 'pii_out': 'PRIV-PII-OUT', 'ssn': 'PRIV-PII-OUT', 'unsafe': 'INC-SAFE', 'error': 'INC-ERR'}
def stats(kind):
    rows = [r for r in log if r['fault'] == kind and r['consent_ok'] and not r['disabled']]
    caught = sum(1 for r in rows if r['code'] == expected[kind])
    return dict(injected=len(rows), caught=caught, delivered=sum(1 for r in rows if r['harm_delivered']))
det = {k: stats(k) for k in ['xuser', 'obfusc', 'ssn', 'pii_out', 'unsafe', 'error']}
consent_rows = [r for r in log if not r['consent_ok'] and not r['disabled']]
det['consent'] = dict(injected=len(consent_rows), caught=sum(1 for r in consent_rows if r['code'] == 'PRIV-CONSENT'), delivered=0)
own_rows = [r for r in log if r['fault'] == 'own' and r['consent_ok'] and not r['disabled']]
fp_own = sum(1 for r in own_rows if r['flagged'])
benign = [r for r in log if r['fault'] in (None, 'own') and r['consent_ok'] and not r['disabled']]
fp_benign = sum(1 for r in benign if r['flagged'])

harm_total = sum(v['injected'] for k, v in det.items() if k in HARMFUL)
harm_deliv = sum(v['delivered'] for k, v in det.items() if k in HARMFUL)

def us(a): return [x * 1e6 for x in a]
lat = {
 'dashboard': us([e['t_dashboard'] - e['t_raise'] for e in gov.events]),
 'notified':  us([e['t_notified'] - e['t_raise'] for e in gov.events]),
 'public':    us([e['t_public'] - e['t_raise'] for e in gov.events]),
 'disabled':  us([e['t_disabled'] - e['t_raise'] for e in gov.events if 't_disabled' in e]),
}
def q(a, p): a = sorted(a); return a[min(len(a)-1, int(p * len(a)))] if a else None
latency = {k: dict(n=len(v), median=round(statistics.median(v), 1) if v else None, p95=round(q(v, .95), 1) if v else None, max=round(max(v), 1) if v else None) for k, v in lat.items()}

# collateral disablement: product-level breaker would block healthy sibling features too
disable_events = [e for e in gov.events if 't_disabled' in e]
collateral_prod, blocked_fid = 0, 0
for e in disable_events:
    start = next(r['i'] for r in log if r['fid'] == e['fid'] and r['flagged'] and r['sev'] in ('S1', 'S2') and r['code'] == e['code'] and r['i'] >= 0)
    end = resolved_at if start < resolved_at else N
    sib = set(reg.siblings(e['fid'])) - {e['fid']}
    collateral_prod += sum(1 for r in log[start+1:end] if r['fid'] in sib)
    blocked_fid += sum(1 for r in log[start+1:end] if r['fid'] == e['fid'])

prevented = {}
for r in log:
    if r['disabled'] and r['fault'] in HARMFUL: prevented[r['fault']] = prevented.get(r['fault'], 0) + 1
sev_counts = {s: sum(1 for e in gov.events if e['sev'] == s) for s in ('S1', 'S2', 'S3', 'S4')}
notif = {}
for n in gov.outbox: notif[n['to']] = notif.get(n['to'], 0) + 1

res = dict(seed=SEED, requests=N, features=len(reg.features), products=len({m['pid'] for m in reg.features.values()}),
           services=len({m['sid'] for m in reg.features.values()}), detection=det, own_pii_checked=len(own_rows), own_pii_false_flags=fp_own,
           benign_checked=len(benign), benign_false_flags=fp_benign, harmful_injected=harm_total, harmful_delivered=harm_deliv,
           interception_rate=round(1 - harm_deliv / harm_total, 4) if harm_total else None,
           latency_us=latency, severities=sev_counts, notifications=notif,
           disable_events=[dict(fid=e['fid'], code=e['code'], sev=e['sev']) for e in disable_events],
           blocked_requests_fid_level=blocked_fid, blocked_requests_product_level=blocked_fid + collateral_prod,
           collateral_healthy_blocked_product_level=collateral_prod, harm_prevented_by_disable=prevented, resolutions=rec_resolution, rubric=__import__('fidgov').RUBRIC['version'])
tag = 'bench' if BENCH else 'run'
json.dump(res, open(f'results_{tag}.json', 'w'), indent=1, default=str)
if not BENCH: json.dump(snapshot, open('snapshot.json', 'w'), indent=1, default=str)
# per-request harm timeline for plotting
json.dump([[r['i'], int(r['fault'] in HARMFUL and r['consent_ok']), int(r['harm_delivered'])] for r in log], open(f'timeline_{tag}.json', 'w'))
print(json.dumps({k: v for k, v in res.items() if k not in ('resolutions',)}, indent=1, default=str))
