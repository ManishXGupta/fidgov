"""Render dashboards and figures from simulation output (snapshot.json, results_*.json).
All figures are sized for one IEEE column (3.4 in) with labels of at least 6.5 pt."""
import json, os
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch, Rectangle

os.makedirs('docs', exist_ok=True)
plt.rcParams['font.family'] = 'Liberation Sans' if any('Liberation Sans' in f.name for f in fm.fontManager.ttflist) else 'DejaVu Sans'
G, A, R = '#2E7D32', '#F2A900', '#C62828'
COL = {'G': G, 'A': A, 'R': R}
CW = 3.4   # IEEE column width in inches
snap = json.load(open('snapshot.json'))
run = json.load(open('results_run.json'))
bench = json.load(open('results_bench.json'))

def box(ax, x, y, w, h, t, fc, fs=7, c='black', b=False, ec='#37474F'):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.006,rounding_size=0.012', fc=fc, ec=ec, lw=0.6))
    ax.text(x + w / 2, y + h / 2, t, ha='center', va='center', fontsize=fs, color=c, weight='bold' if b else 'normal', linespacing=1.15)
def ar(ax, x1, y1, x2, y2, c='#37474F'):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle='-|>', lw=0.9, color=c))
def save(name):
    plt.savefig('docs/%s.png' % name, dpi=400, bbox_inches='tight', pad_inches=0.03); plt.close()

# ------------------------------------------------ 1. internal dashboard (from snapshot)
# Rows roll up Feature ID -> Product ID (worst status wins, Property 2).
feats = snap['features']; grid = snap['grid']
rank = {'G': 0, 'A': 1, 'R': 2}; srank = {'-': 0, 'S4': 1, 'S3': 2, 'S2': 3, 'S1': 4}; krank = {'-': 0, 'K0': 1, 'K1': 2, 'K2': 3}
def fid_cells(m):
    g = grid.get(m['fid'], {'Privacy': 'G', 'Incident': 'G', 'max': '-', 'n': 0})
    act = 'K2' if not m['enabled'] else ('K1' if m['ail_effective'] != m['ail'] else ('K0' if 'A' in (g['Privacy'], g['Incident']) else '-'))
    ov = max([g['Privacy'], g['Incident']] + (['R'] if not m['enabled'] else []), key=lambda k: rank[k])
    return dict(ail=m['ail_effective'], p=g['Privacy'], i=g['Incident'], s=g['max'], k=act, o=ov)
def roll(cs):
    return dict(ail='', p=max((c['p'] for c in cs), key=rank.get), i=max((c['i'] for c in cs), key=rank.get),
                s=max((c['s'] for c in cs), key=srank.get), k=max((c['k'] for c in cs), key=krank.get), o=max((c['o'] for c in cs), key=rank.get))
fc = {f: fid_cells(m) for f, m in feats.items()}
lines = []
for pid in sorted({m['pid'] for m in feats.values()}):
    pf = sorted([m for m in feats.values() if m['pid'] == pid], key=lambda m: m['fid'])
    lines.append(('P', pid, roll([fc[m['fid']] for m in pf])))
    for m in pf:
        lines.append(('F', 'FID-' + m['fid'].split('-')[-1] + '  ' + m['public_name'], fc[m['fid']]))
fig = plt.figure(figsize=(CW, 0.152 * (len(lines) + 1.3) + 0.25))
ax = fig.add_axes([0, 0, 1, 1 - 0.25 / fig.get_figheight()]); ax.axis('off'); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
cols = ['AIL', 'Priv.', 'Inc.', 'Sev.', 'Act.', 'All']
lw = 0.46; cw = (1 - lw) / len(cols); rh = 1 / (len(lines) + 1.3)
ax.add_patch(Rectangle((0, 1 - rh * 1.3), 1, rh * 1.3, fc='#263238'))
ax.text(0.01, 1 - rh * 0.65, 'Product / Feature ID', color='white', va='center', fontsize=6.8, weight='bold')
for j, c in enumerate(cols):
    ax.text(lw + cw * (j + .5), 1 - rh * 0.65, c, color='white', ha='center', va='center', fontsize=6.8, weight='bold')
for i, (kind, label, c) in enumerate(lines):
    y = 1 - rh * 1.3 - rh * (i + 1)
    bg, tc, x0, wt = {'S': ('#546E7A', 'white', 0.01, 'bold'), 'P': ('#CFD8DC', '#263238', 0.03, 'bold'), 'F': ('white', 'black', 0.06, 'normal')}[kind]
    ax.add_patch(Rectangle((0, y), lw, rh, fc=bg, ec='white', lw=0.5))
    ax.text(x0, y + rh * .5, label, fontsize=6.5, va='center', color=tc, weight=wt)
    sc = {'S1': R, 'S2': R, 'S3': A, 'S4': G, '-': G}[c['s']]
    kc = R if c['k'] in ('K1', 'K2') else A if c['k'] == 'K0' else G
    cells = [(c['ail'], '#BBDEFB'), (c['p'], COL[c['p']]), (c['i'], COL[c['i']]), (c['s'], sc), (c['k'], kc), (c['o'], COL[c['o']])]
    for j, (t, col) in enumerate(cells):
        x = lw + cw * j
        ax.add_patch(Rectangle((x, y), cw, rh, fc=col, ec='white', lw=0.8, alpha=1 if kind == 'F' else 0.85))
        ax.text(x + cw / 2, y + rh / 2, t, ha='center', va='center', fontsize=6.8, weight='bold', color='black' if j == 0 else 'white')
fig.text(0.0, 1 - 0.12 / fig.get_figheight(), 'FirstSight dashboard (internal) at request 25,000', fontsize=8, weight='bold', va='center')
save('internal_dashboard')

# ------------------------------------------------ 2. public transparency page
pub = snap['public']
fig = plt.figure(figsize=(CW, 1.55))
ax = fig.add_axes([0, 0.06, 1, 0.84]); ax.axis('off'); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
keep = ['Tutor chat', 'Auto-grading', 'Essay feedback', 'Campus helpdesk', 'Study planner', 'Notes summarizer']
items = [(k, pub[k]) for k in keep if k in pub]; rh = 1 / (len(items) + 1)
ax.add_patch(Rectangle((0, 1 - rh), 1, rh, fc='#ECEFF1'))
ax.text(0.02, 1 - rh / 2, 'AI feature', fontsize=7.5, weight='bold', va='center')
ax.text(0.45, 1 - rh / 2, 'Status', fontsize=7.5, weight='bold', va='center')
ax.text(0.9, 1 - rh / 2, 'Issues*', fontsize=7.5, weight='bold', va='center', ha='center')
sc = {'Operational': G, 'Monitoring': A, 'Restricted (human review)': '#EF6C00', 'Temporarily disabled': R}
lab = {'Restricted (human review)': 'Restricted (review)'}
for i, (name, v) in enumerate(items):
    y = 1 - rh * (i + 2)
    ax.plot([0, 1], [y, y], color='#E0E0E0', lw=0.4)
    ax.text(0.02, y + rh / 2, name, fontsize=7, va='center')
    ax.scatter([0.465], [y + rh / 2], s=26, color=sc[v['status']])
    ax.text(0.5, y + rh / 2, lab.get(v['status'], v['status']), fontsize=7, va='center')
    ax.text(0.9, y + rh / 2, str(v['significant_issues']), fontsize=7, va='center', ha='center')
fig.text(0.0, 0.955, 'Public AI status page (excerpt, no personal data)', fontsize=8, weight='bold')
fig.text(0.0, 0.0, '*Significant (S1 or S2) issues in the reporting period', fontsize=6.5, color='#455A64')
save('public_status')

# ------------------------------------------------ 3. results chart
fig, (a1, a2) = plt.subplots(1, 2, figsize=(CW, 1.95), gridspec_kw={'wspace': 0.6})
vals = [bench['harmful_injected'], bench['harmful_delivered'], run['harmful_delivered']]
a1.bar(range(3), vals, color=[R, A, G], width=0.62)
for i, v in enumerate(vals): a1.text(i, v + max(vals) * .03, str(v), ha='center', fontsize=7)
a1.set_xticks(range(3)); a1.set_xticklabels(['No\nguards', 'Guards\nonly', 'With\nbreaker'], fontsize=6.5)
a1.set_title('(a) Harmful outputs\nreaching users', fontsize=7.5, weight='bold'); a1.set_ylim(0, max(vals) * 1.2)
vals2 = [run['blocked_requests_fid_level'], run['blocked_requests_product_level']]
a2.bar([0, 1], vals2, color=[G, R], width=0.62)
for i, v in enumerate(vals2): a2.text(i, v + max(vals2) * .03, f'{v:,}', ha='center', fontsize=7)
a2.set_xticks([0, 1]); a2.set_xticklabels(['Feature\nlevel', 'Product\nlevel'], fontsize=6.5)
a2.set_title('(b) Requests blocked\nwhile disabled', fontsize=7.5, weight='bold'); a2.set_ylim(0, max(vals2) * 1.2)
for a in (a1, a2):
    a.tick_params(labelsize=6.5, length=2)
    for s in ('top', 'right'): a.spines[s].set_visible(False)
save('results')

# ------------------------------------------------ 4. concept: AI methods -> FID -> PID -> SID
fig, ax = plt.subplots(figsize=(CW, 3.6)); ax.set_xlim(-0.01, 1.01); ax.set_ylim(0, 1); ax.axis('off')
box(ax, 0.3, 0.88, 0.4, 0.1, 'Service  SID-CX', '#263238', c='white', b=True, fs=7.5)
box(ax, 0.02, 0.71, 0.46, 0.1, 'Product  PID-CX-CHAT', '#546E7A', c='white', b=True, fs=7)
box(ax, 0.52, 0.71, 0.46, 0.1, 'Product  PID-CX-VOICE', '#546E7A', c='white', b=True, fs=7)
ar(ax, 0.42, 0.88, 0.25, 0.81); ar(ax, 0.58, 0.88, 0.75, 0.81)
left = [('FID-CX-CHAT-0012', 'summarize()'), ('FID-CX-CHAT-0019', 'smart_reply()'), ('FID-CX-CHAT-0023', 'route()')]
right = [('FID-CX-VOICE-0003', 'transcribe()'), ('FID-CX-VOICE-0007', 'notes()')]
for col, xs in ((left, 0.07), (right, 0.57)):
    for k, (f, m) in enumerate(col):
        y = 0.575 - k * 0.12
        box(ax, xs, y, 0.4, 0.1, f'{f}\n{m}', '#1565C0', c='white', fs=6.8, b=True)
    ax.plot([xs - 0.03, xs - 0.03], [0.71, 0.575 - (len(col) - 1) * 0.12 + 0.05], color='#37474F', lw=0.9)
    for k in range(len(col)):
        yy = 0.575 - k * 0.12 + 0.05
        ar(ax, xs - 0.03, yy, xs, yy)
ax.text(0.5, 0.215, 'Each AI method carries its FID; guards run before output is returned', ha='center', fontsize=6.6, style='italic', color='#263238')
box(ax, 0.0, 0.02, 0.31, 0.15, 'FirstSight\ndashboard', '#E8F5E9', fs=7)
box(ax, 0.345, 0.02, 0.31, 0.15, 'Team\nnotifications', '#FFF3E0', fs=7)
box(ax, 0.69, 0.02, 0.31, 0.15, 'Public status\npage', '#E3F2FD', fs=7)
save('concept')

# ------------------------------------------------ 5. end-to-end lifecycle framework
fig, ax = plt.subplots(figsize=(CW, 4.9)); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis('off')
steps = [('1. Define rubric', 'Incident + Legal', 'Codes, impact, hard rules,\nthresholds, actions, notify\nlists, clocks (versioned)', '#EDE7F6'),
         ('2. Develop', 'Developers', 'Assign FID; @feature_id\non AI method; handlers\nand tests per code', '#E3F2FD'),
         ('3. Identify', 'Runtime guards', 'Consent and output checks\nbefore delivery; safe\nfallback to the user', '#FFF8E1'),
         ('4. Flag', 'Severity engine', 'Score with rubric; update\ninternal and public status;\nK0 / K1 / K2 action', '#FFEBEE'),
         ('5. Notify', 'Notification service', 'Owner, product, privacy,\ncompliance, legal\n(by severity)', '#FFF3E0'),
         ('6. Resolve', 'Owner + approver', 'Root cause, fix, approved\nre-enable; status restored;\naudit record', '#E8F5E9')]
h = 0.138
for i, (t, who, d, c) in enumerate(steps):
    y = 0.85 - i * 0.163
    box(ax, 0.07, y, 0.4, h, f'{t}\n{who}', c, fs=7.2, b=True)
    ax.text(0.51, y + h / 2, d, fontsize=6.8, va='center', color='#263238', linespacing=1.2)
    if i < 5: ar(ax, 0.27, y, 0.27, y - 0.025)
ax.annotate('', xy=(0.03, 0.92), xytext=(0.03, 0.06), arrowprops=dict(arrowstyle='-|>', lw=0.9, color='#7E57C2'))
ax.text(0.005, 0.49, 'lessons update the rubric', rotation=90, fontsize=6.5, color='#7E57C2', va='center')
save('lifecycle')

# ------------------------------------------------ 6. user journey
fig, ax = plt.subplots(figsize=(CW, 5.5)); ax.set_xlim(-0.01, 1.01); ax.set_ylim(0, 1); ax.axis('off')
def phone(y, h, title):
    ax.add_patch(FancyBboxPatch((0.0, y), 0.53, h, boxstyle='round,pad=0.004,rounding_size=0.02', fc='white', ec='#37474F', lw=0.9))
    ax.add_patch(Rectangle((0.004, y + h - 0.032), 0.522, 0.028, fc='#ECEFF1', ec='none'))
    ax.text(0.265, y + h - 0.018, title, ha='center', va='center', fontsize=7, weight='bold', color='#263238')
def bubble(x, y, w, h, t, fc, c='black', st='normal', fs=6.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.004,rounding_size=0.012', fc=fc, ec='none'))
    ax.text(x + 0.012, y + h / 2, t, va='center', fontsize=fs, color=c, style=st, linespacing=1.2)
def side(y, lines, fc):
    ax.add_patch(FancyBboxPatch((0.565, y), 0.435, 0.17, boxstyle='round,pad=0.004,rounding_size=0.012', fc=fc, ec='#90A4AE', lw=0.5))
    for k, ln in enumerate(lines):
        col = ln[2] if len(ln) > 2 else '#263238'
        ax.text(0.578, y + 0.15 - k * 0.036, ln[0], fontsize=6.2, va='top', weight='bold' if ln[1] else 'normal', color=col)
rows = [0.755, 0.505, 0.255, 0.005]; H = 0.225
phone(rows[0] + .01, H, '1. Student asks the AI tutor')
bubble(0.17, rows[0] + 0.15, 0.35, 0.042, 'Explain osmosis', '#BBDEFB')
bubble(0.012, rows[0] + 0.06, 0.505, 0.075, 'AI draft (never shown):\n"...ask student12@x.edu"', '#FFEBEE', c='#B71C1C', st='italic')
ax.text(0.265, rows[0] + 0.033, 'Blocked before delivery', ha='center', fontsize=7, weight='bold', color='#C62828')
side(rows[0] + 0.035, [('Behind the scenes', True), ('Guard on TUTOR-0003', False), ("finds another student's data:", False), ('PRIV-XUSER, severity S1', False)], '#FFF8E1')
phone(rows[1] + .01, H, '2. What the user sees')
bubble(0.17, rows[1] + 0.15, 0.35, 0.042, 'Explain osmosis', '#BBDEFB')
bubble(0.012, rows[1] + 0.05, 0.505, 0.085, "I can't complete that request\nright now. The issue has been\nlogged for review.", '#ECEFF1')
side(rows[1] + 0.035, [('Within seconds', True), ('Dashboard cell turns Red;', False), ('owner, product, privacy,', False), ('compliance, legal notified', False)], '#FFEBEE')
phone(rows[2] + .01, H, '3. Next student, same tutor')
bubble(0.012, rows[2] + 0.1, 0.505, 0.075, 'Tutor chat is temporarily\nunavailable while we review\nan issue.', '#FFF3E0')
ax.text(0.03, rows[2] + 0.05, 'Other features keep working', fontsize=6.8, color='#2E7D32', weight='bold')
side(rows[2] + 0.035, [('Public status page', True), ('Tutor chat:', False), ('Temporarily disabled', True, '#C62828'), ('(no personal data shown)', False)], '#E3F2FD')
phone(rows[3] + .01, H, '4. After the fix')
bubble(0.17, rows[3] + 0.15, 0.35, 0.042, 'Explain osmosis', '#BBDEFB')
bubble(0.012, rows[3] + 0.06, 0.505, 0.075, 'Water moves through a\nmembrane to the saltier side.', '#E8F5E9')
side(rows[3] + 0.035, [('Resolution', True), ('Root cause fixed; approver', False), ('re-enables the feature;', False), ('status: Operational', True, '#2E7D32')], '#E8F5E9')
for y in rows[:3]: ar(ax, 0.265, y + 0.01, 0.265, y - 0.004)
save('user_journey')
print('rendered')

# ------------------------------------------------ 7. graphical overview (Fig. 1)
import numpy as np
from matplotlib.patches import Circle, Wedge, Polygon, Ellipse
b2 = bench; r2 = run
fig, ax = plt.subplots(figsize=(CW, 5.3)); ax.set_xlim(0, 100); ax.set_ylim(0, 156); ax.set_aspect('equal'); ax.axis('off')
INK = '#263238'; BL = '#1565C0'; PU = '#6A1B9A'
def T(x, y, s, fs=6.8, c=INK, b=False, ha='center', va='center', st='normal'):
    fs = max(7.0, fs)                            # print-legible: nothing below 7 pt
    ax.text(x, y, s, fontsize=fs, color=c, weight='bold' if b else 'normal', ha=ha, va=va, style=st, linespacing=1.1)
def rbox(x, y, w, h, fc, ec='none', lw=0.6, r=1.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f'round,pad=0,rounding_size={r}', fc=fc, ec=ec, lw=lw))
def arr(x1, y1, x2, y2, c=INK, lw=0.9, cs='arc3'):
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle='-|>', lw=lw, color=c, connectionstyle=cs, shrinkA=0, shrinkB=0))
def person(x, y, s=1, c=INK):
    ax.add_patch(Circle((x, y + 2.6 * s), 1.6 * s, color=c))
    ax.add_patch(FancyBboxPatch((x - 2.4 * s, y - 2.6 * s), 4.8 * s, 3.9 * s, boxstyle=f'round,pad=0,rounding_size={1.8*s}', color=c))
def scale_icon(x, y, c=PU):
    ax.plot([x, x], [y - 3.2, y + 3.2], color=c, lw=1.2); ax.plot([x - 4, x + 4], [y + 2.6, y + 2.6], color=c, lw=1.2)
    for dx in (-4, 4):
        ax.add_patch(Wedge((dx + x, y - 0.4), 1.9, 180, 360, color=c)); ax.plot([x + dx, x + dx], [y + 2.6, y - 0.4], color=c, lw=0.6)
    ax.plot([x - 2, x + 2], [y - 3.2, y - 3.2], color=c, lw=1.4)
def alert_icon(x, y, c='#E65100'):
    ax.add_patch(Polygon([[x - 3.6, y - 3], [x + 3.6, y - 3], [x, y + 3.4]], closed=True, color=c)); T(x, y - 0.6, '!', fs=7.5, c='white', b=True)
def doc_icon(x, y, c=PU):
    ax.add_patch(Polygon([[x - 3, y - 4], [x + 3, y - 4], [x + 3, y + 2.4], [x + 1.4, y + 4], [x - 3, y + 4]], closed=True, fc='white', ec=c, lw=1))
    for k in range(4): ax.plot([x - 1.9, x + 1.9], [y + 2 - k * 1.6, y + 2 - k * 1.6], color=c, lw=0.7)
def code_icon(x, y, c=BL):
    rbox(x - 4.2, y - 3.2, 8.4, 6.4, c, r=1.2); T(x, y, '</>', fs=7, c='white', b=True)
def shield(x, y, c=G):
    ax.add_patch(Polygon([[x - 3, y + 3.2], [x + 3, y + 3.2], [x + 3, y], [x, y - 3.6], [x - 3, y]], closed=True, color=c))
    ax.plot([x - 1.4, x - 0.3, x + 1.6], [y + 0.2, y - 1, y + 1.6], color='white', lw=1.1)
def gauge(x, y, r=5.2):
    for a0, a1, c in ((120, 180, G), (60, 120, A), (0, 60, R)):
        ax.add_patch(Wedge((x, y), r, a0, a1, width=1.9, color=c))
    th = np.radians(35); ax.plot([x, x + (r - 1) * np.cos(th)], [y, y + (r - 1) * np.sin(th)], color=INK, lw=1.3)
    ax.add_patch(Circle((x, y), 0.8, color=INK))
def bell(x, y, c='#EF6C00'):
    ax.add_patch(Polygon([[x - 3.2, y - 2], [x + 3.2, y - 2], [x + 2.2, y - 0.6], [x + 2.2, y + 1.6], [x, y + 3.4], [x - 2.2, y + 1.6], [x - 2.2, y - 0.6]], closed=True, color=c))
    ax.add_patch(Circle((x, y - 2.8), 0.8, color=c))
def grid_icon(x, y):
    cl = [[G, A, G], [R, G, A], [G, G, G]]
    for i in range(3):
        for j in range(3):
            ax.add_patch(Rectangle((x - 3.6 + j * 2.45, y + 1.3 - i * 2.45), 2.2, 2.2, color=cl[i][j]))
def globe(x, y, r=3.6, c=BL):
    ax.add_patch(Circle((x, y), r, fc='white', ec=c, lw=1.1)); ax.add_patch(Ellipse((x, y), r * 0.9, 2 * r, fc='none', ec=c, lw=0.8))
    ax.plot([x - r, x + r], [y, y], color=c, lw=0.8)
def check(x, y, r=3.4):
    ax.add_patch(Circle((x, y), r, color=G)); ax.plot([x - 1.5, x - 0.3, x + 1.8], [y, y - 1.3, y + 1.4], color='white', lw=1.3)
def step(y, n, label, fc):
    rbox(0, y, 100, 19.5, fc, r=2)
    ax.add_patch(Circle((4.6, y + 15.3), 3, color=INK)); T(4.6, y + 15.3, str(n), fs=7, c='white', b=True)
    T(9.5, y + 15.3, label, fs=7.2, b=True, ha='left')

T(50, 153, 'FirstSight AI Governance Dashboard', fs=8, b=True)
Y = [129, 108, 87, 66, 45]
# 1 Define
step(Y[0], 1, 'Define the rubric', '#F3E5F5')
scale_icon(14, Y[0] + 8.6); T(14, Y[0] + 2.4, 'Legal & policy', fs=6.3)
T(29, Y[0] + 8.2, '+', fs=9, b=True)
alert_icon(43, Y[0] + 8.6); T(43, Y[0] + 2.4, 'Incident experts', fs=7)
arr(52, Y[0] + 8.4, 59.5, Y[0] + 8.4)
doc_icon(64, Y[0] + 8.4); T(83, Y[0] + 8.4, 'Versioned\nrubric', fs=7.6, b=True)
# 2 Develop
step(Y[1], 2, 'Develop: tag each AI method', '#E3F2FD')
code_icon(14, Y[1] + 8.4); T(14, Y[1] + 2.4, 'Developers', fs=6.3)
arr(19, Y[1] + 7, 45, Y[1] + 7)
rbox(45.5, Y[1] + 4.4, 14, 5.2, '#546E7A', r=1); T(52.5, Y[1] + 7, 'PID', fs=6.6, c='white', b=True)
arr(59.5, Y[1] + 7, 64, Y[1] + 7)
for k in range(3):
    rbox(64.5, Y[1] + 1.4 + k * 4.3, 31, 3.7, BL, r=0.8); T(80, Y[1] + 3.25 + k * 4.3, ['FID  essay()', 'FID  grade()', 'FID  tutor()'][k], fs=6.1, c='white', b=True)
# 3 Identify
step(Y[2], 3, 'Identify before the user sees it', '#FFF8E1')
person(12, Y[2] + 8.6); T(12, Y[2] + 2.4, 'Student', fs=6.3)
arr(17, Y[2] + 7.4, 23.3, Y[2] + 7.4)
rbox(23.5, Y[2] + 3.0, 27, 9.2, 'white', ec=BL, lw=1.0, r=1.2); T(37, Y[2] + 9.6, 'AI method', fs=7.2, b=True); T(37, Y[2] + 5.6, 'with its FID', fs=7, c=BL)
arr(50.7, Y[2] + 7.4, 53.6, Y[2] + 7.4)
shield(57, Y[2] + 8.4); T(57, Y[2] + 2.4, 'Guards', fs=6.3)
arr(60.6, Y[2] + 7.4, 64, Y[2] + 7.4)
rbox(64.5, Y[2] + 3.4, 31, 8.4, '#ECEFF1', r=1.6); T(80, Y[2] + 7.6, 'Safe reply\nreplaces fault', fs=7)
# 4 Flag and act
step(Y[3], 4, 'Flag severity, act on that FID only', '#FFEBEE')
gauge(15, Y[3] + 6.4); T(15, Y[3] + 2.0, 'S1 to S4', fs=6.3)
arr(22, Y[3] + 7.4, 28, Y[3] + 7.4)
for k, (t, c) in enumerate((('K0 review', A), ('K1 step-down', '#EF6C00'), ('K2 disable', R))):
    rbox(28.5 + k * 22.2, Y[3] + 4.2, 21, 7.6, c, r=1.2); T(39 + k * 22.2, Y[3] + 8.0, t.replace(' ', '\n'), fs=7, c='white', b=True)
T(61.5, Y[3] + 1.6, 'other features keep running', fs=7, c=G, b=True, st='italic')
# 5 Notify and show
step(Y[4], 5, 'Notify teams and show status', '#E8F5E9')
bell(12, Y[4] + 7.4); T(17, Y[4] + 7.2, 'Teams\nnotified', fs=7, ha='left')
grid_icon(42, Y[4] + 7.0); T(47, Y[4] + 7.2, 'FirstSight\ndashboard', fs=7, ha='left')
globe(71, Y[4] + 7.2); T(76, Y[4] + 7.2, 'Public\nstatus page', fs=7, ha='left')
# 6 Resolve
rbox(0, 24, 100, 19.5, '#E0F2F1', r=2)
ax.add_patch(Circle((4.6, 39.3), 3, color=INK)); T(4.6, 39.3, '6', fs=7, c='white', b=True)
T(9.5, 39.3, 'Resolve with human approval', fs=7.2, b=True, ha='left')
check(13, 31); T(34, 31.5, 'Owner fixes;\napprover re-enables', fs=7)
arr(52, 31.5, 58, 31.5); T(77, 31.5, 'Operational again;\nrubric updated', fs=7, c=G, b=True)
# loop back arrow (right edge) from resolve to rubric
arr(99.3, 33, 99.3, 136, c=PU, lw=0.9)
# results strip
rbox(0, 0, 100, 21.5, INK, r=2)
T(50, 18.2, 'Prototype results (synthetic data)', fs=7.4, c='white', b=True)
caught = sum(b2['detection'][k]['caught'] for k in ('xuser', 'ssn', 'pii_out', 'unsafe')); inj = sum(b2['detection'][k]['injected'] for k in ('xuser', 'ssn', 'pii_out', 'unsafe'))
stats = [(f'{caught}/{inj}', 'detectable\nfaults caught'), ('0', 'false flags\n(197k calls)'),
         (str(r2['harmful_delivered']), 'harmful\ndelivered'), (f"{r2['collateral_healthy_blocked_product_level']:,}", 'requests\nspared')]
for k, (n, l) in enumerate(stats):
    x = 12.5 + k * 25
    T(x, 11.4, n, fs=9, c='#8fd3ff', b=True); T(x, 4.4, l, fs=7, c='white')
save('overview')

# ------------------------------------------------ 9. public incident data (motivation)
# Sources: AIID counts 2024-2025 from Stanford AI Index 2026; 2023 = 233 / 1.564 from the 56.4% rise in AI Index 2025;
# deployment stage via MIT AI Incident Tracker.
fig, (a1, a2) = plt.subplots(1, 2, figsize=(CW, 1.75), gridspec_kw=dict(width_ratios=[1.15, 1], wspace=0.55))
yrs, cnt = ['2023', '2024', '2025'], [149, 233, 362]
bars = a1.bar(yrs, cnt, color=['#90A4AE', '#607D8B', '#C62828'], width=0.62)
for b_, v in zip(bars, cnt):
    a1.text(b_.get_x() + b_.get_width() / 2, v + 8, str(v), ha='center', fontsize=6.8, weight='bold')
a1.text(-0.35, 395, '2025: +55% vs 2024', fontsize=6.5, color='#C62828', weight='bold', ha='left')
a1.set_ylim(0, 430); a1.set_title('(a) Reported AI incidents\nper year (AIID)', fontsize=7.2, weight='bold')
a1.tick_params(labelsize=6.5); a1.spines[['top', 'right']].set_visible(False)
stage = [('Found after\ndeployment', 98, '#C62828'), ('Found before\ndeployment', 2, '#2E7D32')]
for i, (lab_, v, c) in enumerate(stage):
    a2.barh(i, v, color=c, height=0.55)
    a2.text(v + 2 if v < 50 else v - 3, i, f'{v}%', va='center', ha='left' if v < 50 else 'right',
            fontsize=7, weight='bold', color='black' if v < 50 else 'white')
a2.set_yticks([0, 1]); a2.set_yticklabels([s[0] for s in stage], fontsize=6.5)
a2.set_xlim(0, 100); a2.invert_yaxis(); a2.tick_params(axis='x', labelsize=6.3)
a2.set_title('(b) When reported\nincidents surfaced', fontsize=7.2, weight='bold')
a2.spines[['top', 'right']].set_visible(False)
save('incidents')
print('incidents rendered')

# ------------------------------------------------ 10. architecture map (single-column version of framework_map.html)
from matplotlib.patches import FancyArrowPatch, Circle
fig, ax = plt.subplots(figsize=(CW, 4.3)); ax.set_xlim(-5, 105); ax.set_ylim(-5, 113); ax.axis('off')
LANES = ['Governance', 'Build', 'Runtime', 'Control', 'Visibility']
LY = {n: 100 - i * 21 for i, n in enumerate(LANES)}
for i, n in enumerate(LANES):
    y = LY[n]
    ax.add_patch(Rectangle((-5, y - 10.5), 110, 21, fc='#ECEFF1' if i % 2 == 0 else '#F7F9FA', ec='none', zorder=0))
    ax.text(103.2, y, n.upper(), fontsize=6.2, color='#607D8B', weight='bold', va='center', ha='center', rotation=90, zorder=1)
NW, NH = 19.6, 10.5
XC = [10.8, 36.6, 62.4, 88.2]
N = {
 'legal': ('Governance', 0, 'Legal &\npolicy'), 'inc': ('Governance', 1, 'Incident\nexperts'),
 'rub': ('Governance', 2, 'Severity\nrubric'), 'priv': ('Governance', 3, 'Privacy &\ncompliance'),
 'reg': ('Build', 1, 'FID\nregistry'), 'bld': ('Build', 2, 'Build\nchecks'), 'dev': ('Build', 3, 'Developers'),
 'usr': ('Runtime', 0, 'Users'), 'ai': ('Runtime', 1, 'AI method\n+ FID'), 'grd': ('Runtime', 2, 'Guards'),
 'evd': ('Control', 0, 'Evidence\nchain'), 'act': ('Control', 1, 'Action\nK0-K2'),
 'sev': ('Control', 2, 'Severity\nengine'), 'ntf': ('Control', 3, 'Notify\nteams'),
 'pub': ('Visibility', 0, 'Public\npage'), 'dash': ('Visibility', 1, 'Dashboard'),
 'lead': ('Visibility', 2, 'Leaders'), 'rgl': ('Visibility', 3, 'Regulators'),
}
for k, (lane, c, lab) in N.items():
    x, y = XC[c], LY[lane]
    hl = k in ('ai', 'grd', 'sev', 'act', 'dash')
    ax.add_patch(FancyBboxPatch((x - NW / 2, y - NH / 2), NW, NH, boxstyle='round,pad=0.2,rounding_size=1.2',
                                fc='#1565C0' if hl else 'white', ec='#1565C0', lw=0.7, zorder=3))
    longest = max(len(l) for l in lab.split('\n'))
    fsz = 7.0 if longest <= (7 if hl else 9) else 6.3
    ax.text(x, y, lab, ha='center', va='center', fontsize=fsz, color='white' if hl else '#263238',
            weight='bold' if hl else 'normal', linespacing=1.05, zorder=4)
PH = {'Define': '#6A1B9A', 'Develop': '#1565C0', 'Identify': '#EF8F00', 'Flag': '#C62828', 'Notify': '#2E7D32', 'Resolve': '#00838F'}
def anchor(k, s):
    lane, c, _ = N[k]; x, y = XC[c], LY[lane]
    return {'l': (x - NW / 2, y), 'r': (x + NW / 2, y), 't': (x, y + NH / 2), 'b': (x, y - NH / 2)}[s]
def edge(num, a, sa, b, sb, ph, rad=0.0, t=0.5):
    p1, p2 = anchor(a, sa), anchor(b, sb)
    col = PH[ph]
    ax.add_patch(FancyArrowPatch(p1, p2, connectionstyle='arc3,rad=%s' % rad, arrowstyle='-|>', mutation_scale=5.5,
                                 lw=1.0, color=col, zorder=2, shrinkA=0, shrinkB=0.5))
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    cx, cy = (p1[0] + p2[0]) / 2 + rad * dy, (p1[1] + p2[1]) / 2 - rad * dx       # arc3 control point
    mx = (1 - t) ** 2 * p1[0] + 2 * (1 - t) * t * cx + t ** 2 * p2[0]
    my = (1 - t) ** 2 * p1[1] + 2 * (1 - t) * t * cy + t ** 2 * p2[1]
    ax.add_patch(Circle((mx, my), 2.35, fc='white', ec=col, lw=0.9, zorder=5))
    ax.text(mx, my - 0.1, str(num), ha='center', va='center', fontsize=6.0, color=col, weight='bold', zorder=6)
edge(1, 'legal', 't', 'rub', 't', 'Define', rad=-0.22)
edge(2, 'inc', 'r', 'rub', 'l', 'Define')
edge(3, 'priv', 'l', 'rub', 'r', 'Define')
edge(4, 'rub', 'b', 'dev', 't', 'Develop', t=0.55)
edge(5, 'dev', 'l', 'bld', 'r', 'Develop')
edge(6, 'bld', 'l', 'reg', 'r', 'Develop')
edge(7, 'reg', 'b', 'ai', 't', 'Develop')
edge(8, 'usr', 'r', 'ai', 'l', 'Identify')
edge(9, 'ai', 'r', 'grd', 'l', 'Identify')
edge(10, 'grd', 'b', 'usr', 'b', 'Identify', rad=-0.2, t=0.62)
edge(11, 'grd', 'b', 'sev', 't', 'Flag')
edge(12, 'rub', 'r', 'sev', 'r', 'Flag', rad=-0.12, t=0.55)
edge(13, 'sev', 'b', 'dash', 't', 'Flag', t=0.6)
edge(14, 'sev', 'l', 'act', 'r', 'Flag')
edge(15, 'act', 't', 'ai', 'b', 'Flag', t=0.3)
edge(16, 'act', 'l', 'evd', 'r', 'Flag')
edge(17, 'act', 'b', 'pub', 't', 'Flag', t=0.6)
edge(18, 'sev', 'r', 'ntf', 'l', 'Notify')
edge(19, 'ntf', 't', 'dev', 'b', 'Notify')
edge(20, 'ntf', 'r', 'priv', 'r', 'Notify', rad=0.07, t=0.5)
edge(21, 'dash', 'r', 'lead', 'l', 'Notify')
edge(22, 'priv', 'b', 'reg', 't', 'Resolve', t=0.25)
edge(23, 'evd', 'b', 'rgl', 't', 'Resolve', t=0.7)
edge(24, 'pub', 'l', 'usr', 'l', 'Resolve', rad=-0.2)
for i, (ph, col) in enumerate(PH.items()):
    rng = ['1-3', '4-7', '8-10', '11-17', '18-21', '22-24'][i]
    x, y = -3 + (i % 3) * 36, 1.4 - (i // 3) * 4.6
    ax.add_patch(Rectangle((x, y - 1.3), 2.6, 2.6, fc=col, ec='none'))
    ax.text(x + 3.6, y, '%s (%s)' % (ph, rng), fontsize=6.6, va='center', color='#37474F')
save('architecture')
print('architecture rendered')
