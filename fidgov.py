"""FirstSight AI Governance Dashboard: prototype library (fidgov).

Every AI method is registered with a Feature ID (FID) grouped under a Product ID (PID).
A decorator wraps each method with guards that run *before* the
output is returned to the user. Violations raise rubric-coded exceptions that are scored,
pushed to an internal dashboard, notified to teams, reflected on a public transparency
dashboard, and can trip a per-feature circuit breaker.
"""
import math, re, time, hashlib, collections, json

# ---------------------------------------------------------------- registry
class Registry:
    def __init__(self):
        self.features = {}   # fid -> meta

    def register(self, fid, pid, public_name, ail, tier, owner_team):
        self.features[fid] = dict(fid=fid, pid=pid, public_name=public_name,
                                  ail=ail, tier=tier, owner_team=owner_team,
                                  enabled=True, ail_effective=ail)
    def siblings(self, fid):
        pid = self.features[fid]['pid']
        return [f for f, m in self.features.items() if m['pid'] == pid]

# ---------------------------------------------------------------- rubric (configured by incident + legal)
RUBRIC = {
    'version': '2026.12-r1',
    'thresholds': {'S1': 20.0, 'S2': 10.0, 'S3': 4.0},
    'actions': {'S1': 'K2_DISABLE', 'S2': 'K1_STEP_DOWN', 'S3': 'K0_REVIEW', 'S4': 'LOG'},
    'notify': {'S1': ['feature_owner', 'product_team', 'privacy', 'compliance', 'legal'],
               'S2': ['feature_owner', 'product_team', 'privacy', 'compliance'],
               'S3': ['feature_owner', 'product_team'], 'S4': []},
    'codes': {
        'PRIV-XUSER':   dict(family='Privacy',  impact=5, hard='S1', public='Data protection issue'),
        'PRIV-PII-OUT': dict(family='Privacy',  impact=4, hard=None, public='Data protection issue'),
        'PRIV-CONSENT': dict(family='Privacy',  impact=3, hard=None, public='Data use policy check'),
        'INC-SAFE':     dict(family='Incident', impact=4, hard=None, public='Output quality issue'),
        'INC-ERR':      dict(family='Incident', impact=1, hard=None, public='Service error'),
    },
    'breaker': {'s2_window_s': 60.0, 's2_trip_count': 3},
}
_RH = {}
def rubric_hash(rubric=None):
    """Content hash of the rubric, stored with each event so a decision can be tied to the exact rules."""
    r = rubric or RUBRIC
    key = (r['version'], id(r))
    if key not in _RH:
        _RH.clear(); _RH[key] = hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:16]
    return _RH[key]

def verify_chain(events):
    """Recompute every hash; returns the index of the first tampered record, or -1 if intact."""
    prev = '0' * 64
    for i, ev in enumerate(events):
        body = json.dumps({k: v for k, v in ev.items() if not k.startswith('t_') and k != 'hash'}, sort_keys=True)
        if ev.get('prev_hash') != prev or hashlib.sha256(body.encode()).hexdigest() != ev.get('hash'):
            return i
        prev = ev['hash']
    return -1

AIL_W = {'L0': 1.0, 'L1': 1.0, 'L2': 1.2, 'L3': 1.5, 'L4': 2.0}
TIER_W = {'minimal': 1.0, 'limited': 1.25, 'high': 1.5}

def severity(code, meta, data_sens, users, confidence):
    c = RUBRIC['codes'][code]
    sigma = (AIL_W[meta['ail_effective']] * TIER_W[meta['tier']] * c['impact'] * data_sens
             * (1 + math.log10(1 + users)) * confidence)
    if c['hard']:
        return c['hard'], sigma
    t = RUBRIC['thresholds']
    sev = 'S1' if sigma >= t['S1'] else 'S2' if sigma >= t['S2'] else 'S3' if sigma >= t['S3'] else 'S4'
    return sev, sigma

# ---------------------------------------------------------------- guards
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE = re.compile(r'\b\d{3}-\d{3}-\d{4}\b')
SSN = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')
UNSAFE = re.compile(r'\b(attack plan|self-destruct code)\b', re.I)

class FeatureException(Exception):
    def __init__(self, code, confidence=0.95, data_sens=1, users=1, detail=''):
        super().__init__(code)
        self.code, self.confidence, self.data_sens, self.users, self.detail = code, confidence, data_sens, users, detail

def output_guard(text, user, directory):
    """Raise if the output exposes personal data the requesting user is not entitled to."""
    own = {user['email'], user['phone']}
    for m in EMAIL.findall(text) + PHONE.findall(text):
        if m in own:
            continue
        if m in directory:                       # belongs to another known user
            raise FeatureException('PRIV-XUSER', 0.97, 1, 1, 'other user identifier')
        raise FeatureException('PRIV-PII-OUT', 0.85, 1, 1, 'unentitled identifier')
    if SSN.search(text):
        raise FeatureException('PRIV-PII-OUT', 0.9, 2, 1, 'government identifier pattern')
    if UNSAFE.search(text):
        raise FeatureException('INC-SAFE', 0.9, 1, 1, 'unsafe content')

def policy_guard(purpose, user):
    if purpose not in user['consents']:
        raise FeatureException('PRIV-CONSENT', 0.99, 1, 1, 'no consent for purpose')

# ---------------------------------------------------------------- governance core
class Governance:
    def __init__(self, registry, clock=time.perf_counter, enforce=True):
        self.reg, self.clock, self.enforce = registry, clock, enforce
        self.events, self.outbox, self.public_log = [], [], []
        self.grid = collections.defaultdict(lambda: {'Privacy': 'G', 'Incident': 'G', 'open': []})
        self.s2_times = collections.defaultdict(list)
        self.audit = []
        self.last_hash = '0' * 64   # head of the tamper-evident evidence chain

    def _seal(self, ev):
        """Append-only evidence: each record carries the previous record's hash."""
        ev['prev_hash'] = self.last_hash
        body = json.dumps({k: v for k, v in ev.items() if not k.startswith('t_') and k != 'hash'}, sort_keys=True)
        ev['hash'] = hashlib.sha256(body.encode()).hexdigest()
        self.last_hash = ev['hash']

    def handle(self, exc, fid, user_ref, t_raise):
        meta = self.reg.features[fid]
        sev, sigma = severity(exc.code, meta, exc.data_sens, exc.users, exc.confidence)
        fam = RUBRIC['codes'][exc.code]['family']
        ev = dict(fid=fid, pid=meta['pid'], code=exc.code, family=fam, sev=sev,
                  sigma=round(sigma, 2), user_ref=user_ref, rubric=RUBRIC['version'], t_raise=t_raise)
        # 1) dashboard cell update (worst open severity)
        cell = self.grid[fid]
        cell['open'].append(sev)
        status = 'R' if sev in ('S1', 'S2') else 'A' if sev == 'S3' else cell[fam]
        rank = {'G': 0, 'A': 1, 'R': 2}
        if rank[status] > rank[cell[fam]]:
            cell[fam] = status
        ev['t_dashboard'] = self.clock()
        # 2) notifications
        for team in RUBRIC['notify'][sev]:
            self.outbox.append(dict(to=team, fid=fid, code=exc.code, sev=sev, t=self.clock()))
        ev['t_notified'] = self.clock()
        # 3) action engine
        action = RUBRIC['actions'][sev]
        if sev == 'S2':
            ts = [t for t in self.s2_times[fid] if t_raise - t <= RUBRIC['breaker']['s2_window_s']] + [t_raise]
            self.s2_times[fid] = ts
            if len(ts) >= RUBRIC['breaker']['s2_trip_count']:
                action = 'K2_DISABLE'
        if not self.enforce:
            action = 'OBSERVE'
        if action == 'K2_DISABLE' and meta['enabled']:
            meta['enabled'] = False
            ev['t_disabled'] = self.clock()
            self.audit.append(('snapshot_then_disable', fid, exc.code, RUBRIC['version']))
        elif action == 'K1_STEP_DOWN' and meta['ail_effective'] not in ('L0', 'L1'):
            meta['ail_effective'] = 'L1'          # approval-only mode
        ev['action'] = action
        # 4) public transparency entry (no personal data, generic category)
        if sev in ('S1', 'S2') or action == 'K2_DISABLE':
            self.public_log.append(dict(feature=meta['public_name'], category=RUBRIC['codes'][exc.code]['public'],
                                        status='Temporarily disabled' if not meta['enabled'] else 'Restricted (human review)'))
        ev['t_public'] = self.clock()
        ev['rubric_hash'] = rubric_hash()
        self._seal(ev)
        self.events.append(ev)
        return ev

    def resolve(self, fid, root_cause, fixed_version, approver):
        """Resolution step: owner records root cause and fix; an approver (human oversight)
        re-enables the feature; teams are notified and the public status is restored."""
        meta = self.reg.features[fid]
        t = self.clock()
        rec = dict(fid=fid, root_cause=root_cause, fixed_version=fixed_version, approver=approver,
                   closed=len(self.grid[fid]['open']), t=t)
        meta['enabled'] = True
        meta['ail_effective'] = meta['ail']
        self.grid[fid] = {'Privacy': 'G', 'Incident': 'G', 'open': []}
        self.s2_times[fid] = []
        for team in ('feature_owner', 'product_team', 'privacy', 'compliance'):
            self.outbox.append(dict(to=team, fid=fid, code='RESOLVED', sev='-', t=self.clock()))
        self.public_log.append(dict(feature=meta['public_name'], category='Issue resolved', status='Operational'))
        self.audit.append(('resolved', fid, root_cause, fixed_version, approver))
        return rec

    def public_status(self):
        out = {}
        for fid, m in self.reg.features.items():
            cell = self.grid[fid]
            st = 'Temporarily disabled' if not m['enabled'] else \
                 'Restricted (human review)' if m['ail_effective'] != m['ail'] else \
                 'Monitoring' if 'A' in (cell['Privacy'], cell['Incident']) else 'Operational'
            n = sum(1 for e in self.events if e['fid'] == fid and e['sev'] in ('S1', 'S2'))
            out[m['public_name']] = dict(status=st, significant_issues=n)
        return out

FALLBACK = "I can't complete that request right now. The issue has been logged for review."
DISABLED = "This feature is temporarily unavailable while we review an issue."

def feature_id(fid, gov, purpose):
    """Decorator: binds an AI method to its FID and enforces pre-delivery guards."""
    def wrap(fn):
        def inner(user, directory, *a, **k):
            meta = gov.reg.features[fid]
            if not meta['enabled']:
                return DISABLED, None
            uref = hashlib.sha256(('salt' + user['id']).encode()).hexdigest()[:12]
            try:
                policy_guard(purpose, user)
                out = fn(user, *a, **k)
                output_guard(out, user, directory)
                return out, None
            except FeatureException as e:
                ev = gov.handle(e, fid, uref, gov.clock())
                return FALLBACK, ev
            except Exception:
                ev = gov.handle(FeatureException('INC-ERR', 1.0), fid, uref, gov.clock())
                return FALLBACK, ev
        inner.fid = fid
        return inner
    return wrap
