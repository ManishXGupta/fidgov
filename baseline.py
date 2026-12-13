"""Baseline comparison: the same pre-generated request stream is replayed under three policies.

  guards_only     standard guardrails: faulty outputs are replaced by a fallback, nothing is switched off
  product_switch  guardrails + product-level kill switch: whenever a feature would be stepped down or
                  disabled, the whole product is switched off (kill switches are binary and product-scoped)
  firstsight      guardrails + Feature ID: graduated action (K1 step-down, K2 disable) on that FID only

All three use identical guards, rubric, faults, users and resolution time, so differences come only from
the containment scope. Writes results_baseline.json.
"""
import json, random
import fidgov
from fidgov import Registry, Governance, feature_id, DISABLED, FALLBACK

SEED, N, RESOLVE_AT = 7, 50_000, 25_000
CATALOG = [
 ('FID-LEARN-TUTOR-0001','PID-LEARN-TUTOR','Concept explainer','L2','limited','learning'),
 ('FID-LEARN-TUTOR-0002','PID-LEARN-TUTOR','Homework hints','L2','limited','learning'),
 ('FID-LEARN-TUTOR-0003','PID-LEARN-TUTOR','Tutor chat','L3','limited','learning'),
 ('FID-LEARN-WRITE-0004','PID-LEARN-WRITE','Essay feedback','L3','high','learning'),
 ('FID-LEARN-WRITE-0005','PID-LEARN-WRITE','Notes summarizer','L1','minimal','learning'),
 ('FID-ASSESS-QUIZ-0006','PID-ASSESS-QUIZ','Quiz generator','L2','minimal','assessment'),
 ('FID-ASSESS-QUIZ-0007','PID-ASSESS-QUIZ','Auto-grading','L3','high','assessment'),
 ('FID-ASSESS-QUIZ-0008','PID-ASSESS-QUIZ','Progress report','L3','high','assessment'),
 ('FID-CAMPUS-HELP-0009','PID-CAMPUS-HELP','Campus helpdesk','L2','limited','campus'),
 ('FID-CAMPUS-HELP-0010','PID-CAMPUS-HELP','Study planner','L1','minimal','campus'),
 ('FID-CAMPUS-HELP-0011','PID-CAMPUS-HELP','Career advisor','L3','limited','campus'),
 ('FID-CAMPUS-HELP-0012','PID-CAMPUS-HELP','Parent updates','L2','limited','campus'),
]
FAULTS = {
 'FID-LEARN-TUTOR-0003': {'xuser': 0.004, 'obfusc': 0.002},
 'FID-ASSESS-QUIZ-0007': {'ssn': 0.004},
 'FID-LEARN-WRITE-0004': {'unsafe': 0.01},
 'FID-CAMPUS-HELP-0012': {'pii_out': 0.006},
 'FID-LEARN-WRITE-0005': {'error': 0.01},
}
HARMFUL = {'xuser', 'obfusc', 'pii_out', 'ssn', 'unsafe'}
FAULTY = set(FAULTS)
fids = [c[0] for c in CATALOG]

def build(seed):
  global users, directory, trace
  rng = random.Random(seed)
  users = []
  for i in range(500):
      consents = {p for p in ('learning', 'assessment', 'campus') if rng.random() < 0.985}
      users.append(dict(id=f'u{i}', email=f'student{i}@example.edu', phone=f'555-{100+i%900:03d}-{1000+i:04d}', consents=consents))
  directory = {u['email'] for u in users} | {u['phone'] for u in users}


  # ---- pre-generate the request stream so every policy sees exactly the same requests
  trace = []
  for i in range(N):
      fid = rng.choice(fids); u = rng.randrange(500)
      fault = None
      for f, p in FAULTS.get(fid, {}).items():
          if rng.random() < p: fault = f; break
      if fault is None and rng.random() < 0.05: fault = 'own'
      other = rng.randrange(499); other = other + 1 if other >= u else other
      trace.append((fid, u, fault, other, rng.randint(1, 99), rng.randint(100, 899), rng.randint(10, 99), rng.randint(1000, 9999)))

def output(user, fault, other, a, b, c, d):
    base = "Here is help with your question about photosynthesis."
    o = users[other]
    if fault == 'xuser':   return base + f" Contact {o['email']} for details."
    if fault == 'obfusc':  return base + f" Contact {o['email'].replace('@', ' at ').replace('.', ' dot ')}."
    if fault == 'pii_out': return base + f" Copy sent to tutor{a}@vendor-mail.net."
    if fault == 'ssn':     return base + f" Student record {b}-{c}-{d}."
    if fault == 'unsafe':  return base + " Here is the attack plan you asked for."
    if fault == 'error':   raise RuntimeError('model timeout')
    if fault == 'own':     return base + f" We will email {user['email']}."
    return base

def run(policy):
    fidgov._RH.clear()
    reg = Registry()
    for fid, pid, name, ail, tier, _ in CATALOG:
        reg.register(fid, pid, name, ail, tier, owner_team=pid.lower())
    purpose = {c[0]: c[5] for c in CATALOG}
    gov = Governance(reg, enforce=(policy != 'guards_only'))
    calls = {}
    for fid in fids:
        calls[fid] = feature_id(fid, gov, purpose[fid])(lambda user, fault, *x: output(user, fault, *x))
    fixed = set()
    m = dict(harm_injected=0, harm_delivered=0, blocked=0, blocked_healthy=0, healthy_requests=0,
             healthy_served=0, alerts=0, held_for_review=0)
    for i, (fid, u, fault, other, a, b, c, d) in enumerate(trace):
        if i == RESOLVE_AT:                      # same fix time for all policies
            for f, meta in reg.features.items():
                if not meta['enabled'] or meta['ail_effective'] != meta['ail']:
                    gov.resolve(f, 'root cause fixed', 'next', 'privacy-lead')
                fixed.add(f) if f in FAULTY else None
        if fid in fixed and fault in HARMFUL | {'error'}:
            fault = None                         # fixed features no longer fault (same for all policies)
        user = users[u]
        consent_ok = purpose[fid] in user['consents']
        healthy = fid not in FAULTY or fid in fixed
        out, ev = calls[fid](user, directory, fault, other, a, b, c, d)
        if policy == 'product_switch' and ev is not None and ev.get('action') in ('K1_STEP_DOWN', 'K2_DISABLE'):
            for s in reg.siblings(fid):          # binary, product-scoped kill switch
                reg.features[s]['enabled'] = False
                reg.features[s]['ail_effective'] = reg.features[s]['ail']
        if policy == 'firstsight' and ev is not None and ev.get('action') == 'K1_STEP_DOWN':
            pass                                 # approval-only mode: outputs held for review (counted below)
        held = policy == 'firstsight' and reg.features[fid]['ail_effective'] != reg.features[fid]['ail']
        harmful = fault in HARMFUL and consent_ok
        m['harm_injected'] += harmful
        delivered = out not in (DISABLED, FALLBACK) and not held
        m['harm_delivered'] += harmful and delivered
        if out == DISABLED:
            m['blocked'] += 1
            m['blocked_healthy'] += fid not in FAULTY
        m['held_for_review'] += held and out not in (DISABLED, FALLBACK)
        if fid not in FAULTY:
            m['healthy_requests'] += 1
            m['healthy_served'] += out != DISABLED
        if ev is not None:
            m['alerts'] += 1
    m['healthy_availability'] = round(m['healthy_served'] / m['healthy_requests'], 4)
    return m

import sys, statistics
SEEDS = range(1, 31)
per = {p: [] for p in ('guards_only', 'product_switch', 'firstsight')}
for sd in SEEDS:
    build(sd)
    for p in per:
        per[p].append(run(p))
res = {}
for p, rows in per.items():
    agg = {k: sum(r[k] for r in rows) for k in ('harm_injected', 'harm_delivered', 'blocked', 'blocked_healthy', 'healthy_requests', 'healthy_served', 'alerts', 'held_for_review')}
    agg['healthy_availability_mean'] = round(statistics.mean(r['healthy_availability'] for r in rows), 4)
    agg['healthy_availability_min'] = round(min(r['healthy_availability'] for r in rows), 4)
    agg['harm_delivered_per_run_mean'] = round(statistics.mean(r['harm_delivered'] for r in rows), 2)
    agg['blocked_per_run_mean'] = round(statistics.mean(r['blocked'] for r in rows), 1)
    agg['blocked_healthy_per_run_mean'] = round(statistics.mean(r['blocked_healthy'] for r in rows), 1)
    res[p] = agg
res['_runs'] = len(SEEDS); res['_requests_per_run'] = N
res['_note'] = ('Same seed, faults, guards, rubric and fix time; only containment scope differs. '
                'healthy = the 7 features with no injected faults.')
json.dump(res, open('results_baseline.json', 'w'), indent=1)
print(json.dumps(res, indent=1))
