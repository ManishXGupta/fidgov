"""Additional experiments: guard overhead, handler throughput, breaker sweep, threshold sensitivity."""
import json, time, random, statistics, copy, importlib
import fidgov
from fidgov import Registry, Governance, feature_id, FeatureException, severity, RUBRIC

out = {}
# ---------------------------------------------------------------- 1. guard overhead per call
reg = Registry(); reg.register('FID-X', 'PID-X', 'X', 'L2', 'limited', 't')
gov = Governance(reg)
user = dict(id='u1', email='user1@example.com', phone='555-100-1001', consents={'support'})
directory = {f'user{i}@example.com' for i in range(500)} | {f'555-{100+i%900:03d}-{1000+i:04d}' for i in range(500)}
text = 'Summary for your request about account activity. We will email user1@example.com.'
plain = lambda u: text
wrapped = feature_id('FID-X', gov, 'support')(lambda u: text)
def bench(fn, n, *a):
    t = time.perf_counter()
    for _ in range(n): fn(*a)
    return (time.perf_counter() - t) / n * 1e6
N = 200_000
reps = [(bench(plain, N, user), bench(wrapped, N, user, directory)) for _ in range(5)]
base = statistics.median(r[0] for r in reps); wr = statistics.median(r[1] for r in reps)
out['overhead_us'] = dict(plain=round(base, 3), wrapped=round(wr, 3), added=round(wr - base, 3))

# ---------------------------------------------------------------- 2. handler throughput
reg2 = Registry()
for i in range(100): reg2.register(f'FID-{i}', f'PID-{i//10}', f'F{i}', 'L2', 'limited', 't')
gov2 = Governance(reg2, enforce=False)
codes = ['PRIV-PII-OUT', 'PRIV-CONSENT', 'INC-SAFE', 'INC-ERR']
rng = random.Random(1)
evs = [(FeatureException(rng.choice(codes), 0.9), f'FID-{rng.randrange(100)}') for _ in range(200_000)]
t = time.perf_counter()
for e, f in evs: gov2.handle(e, f, 'u', time.perf_counter())
dt = time.perf_counter() - t
out['throughput_events_per_s'] = int(len(evs) / dt)
# evidence chain: verification time and tamper detection over all 200,000 records
t = time.perf_counter(); intact = fidgov.verify_chain(gov2.events); dtv = time.perf_counter() - t
gov2.events[100_000]['sev'] = 'S4'
out['chain'] = dict(records=len(gov2.events), verify_s=round(dtv, 2), intact=intact == -1,
                    tamper_detected_at=fidgov.verify_chain(gov2.events))

# ---------------------------------------------------------------- 3. breaker sweep (S2 trip count k)
def run_breaker(k, n=50_000, seed=7, p_fault=0.004):
    RUBRIC['breaker']['s2_trip_count'] = k
    r = Registry()
    r.register('FID-DOC', 'PID-LEND', 'Document reader', 'L2', 'high', 't')
    r.register('FID-QA', 'PID-LEND', 'Applicant Q&A', 'L2', 'limited', 't')
    g = Governance(r)
    u = dict(id='u', email='u@example.com', phone='555-100-1000', consents={'credit'})
    rr = random.Random(seed)
    def doc(us, fault):
        return 'Ref 123-45-6789.' if fault else 'Document summary.'
    m = feature_id('FID-DOC', g, 'credit')(doc)
    faults = blocked = 0
    for i in range(n):
        fault = rr.random() < p_fault
        o, ev = m(u, set(), fault)
        if o.startswith('This feature is temporarily'):
            blocked += 1
            if fault: faults += 1
    s2 = sum(1 for e in g.events if e['sev'] == 'S2')
    return dict(k=k, s2_flagged=s2, prevented_while_off=faults, blocked=blocked)
out['breaker_sweep'] = [run_breaker(k) for k in (1, 2, 3, 5, 10)]
RUBRIC['breaker']['s2_trip_count'] = 3

# ---------------------------------------------------------------- 4. threshold sensitivity
reg3 = Registry()
combos = [(a, t) for a in ('L1', 'L2', 'L3', 'L4') for t in ('minimal', 'limited', 'high')]
for i, (a, t) in enumerate(combos): reg3.register(f'F{i}', 'P', 'n', a, t, 'o')
rng = random.Random(3)
sample = []
for _ in range(20_000):
    code = rng.choice(['PRIV-PII-OUT', 'PRIV-CONSENT', 'INC-SAFE', 'INC-ERR'])
    meta = reg3.features[f'F{rng.randrange(len(combos))}']
    sample.append((code, meta, rng.choice([1, 1, 1, 2, 3]), rng.choice([1, 1, 2, 5, 20, 100]), rng.uniform(0.6, 1.0)))
base_t = dict(RUBRIC['thresholds'])
sens = []
for f in (0.5, 0.75, 1.0, 1.5, 2.0):
    RUBRIC['thresholds'] = {k: v * f for k, v in base_t.items()}
    cnt = {'S1': 0, 'S2': 0, 'S3': 0, 'S4': 0}
    for c, m, d, u, k in sample:
        cnt[severity(c, m, d, u, k)[0]] += 1
    sens.append(dict(scale=f, **{s: round(100 * v / len(sample), 1) for s, v in cnt.items()}))
RUBRIC['thresholds'] = base_t
out['threshold_sensitivity'] = sens
# AIL effect: same exception, different autonomy
ail = []
for a in ('L1', 'L2', 'L3', 'L4'):
    m = dict(ail=a, ail_effective=a, tier='limited')
    ail.append(dict(ail=a, sigma=round(severity('INC-SAFE', m, 1, 5, 0.9)[1], 2), sev=severity('INC-SAFE', m, 1, 5, 0.9)[0]))
out['ail_effect'] = ail
json.dump(out, open('results_experiments.json', 'w'), indent=1)
print(json.dumps(out, indent=1))
