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
feats = snap['features']; grid = snap['grid']
rows = sorted(feats.values(), key=lambda m: (m['sid'], m['pid'], m['fid']))
fig = plt.figure(figsize=(CW, 5.3))
ax = fig.add_axes([0, 0, 1, 0.955]); ax.axis('off'); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
cols = ['AIL', 'Priv.', 'Inc.', 'Sev.', 'Act.', 'All']
lw = 0.44; cw = (1 - lw) / len(cols); rh = 1 / (len(rows) + 1.3)
ax.add_patch(Rectangle((0, 1 - rh * 1.3), 1, rh * 1.3, fc='#263238'))
ax.text(0.01, 1 - rh * 0.65, 'Feature ID', color='white', va='center', fontsize=7.5, weight='bold')
for j, c in enumerate(cols):
    ax.text(lw + cw * (j + .5), 1 - rh * 0.65, c, color='white', ha='center', va='center', fontsize=7, weight='bold')
prev = None
for i, m in enumerate(rows):
    y = 1 - rh * 1.3 - rh * (i + 1)
    if m['pid'] != prev:
        ax.plot([0, 1], [y + rh, y + rh], color='#263238', lw=0.8); prev = m['pid']
    g = grid.get(m['fid'], {'Privacy': 'G', 'Incident': 'G', 'max': '-', 'n': 0})
    ax.add_patch(Rectangle((0, y), lw, rh, fc='#F5F5F5' if i % 2 else 'white', ec='none'))
    ax.text(0.01, y + rh * .67, m['fid'].replace('FID-', ''), fontsize=7, weight='bold', va='center')
    ax.text(0.01, y + rh * .28, m['public_name'], fontsize=6.5, va='center', color='#37474F')
    act = 'K2' if not m['enabled'] else ('K1' if m['ail_effective'] != m['ail'] else ('K0' if 'A' in (g['Privacy'], g['Incident']) else '-'))
    rank = {'G': 0, 'A': 1, 'R': 2}
    ov = max([g['Privacy'], g['Incident']] + (['R'] if not m['enabled'] else []), key=lambda k: rank[k])
    ail = m['ail_effective']
    cells = [(ail, '#BBDEFB'), (g['Privacy'], COL[g['Privacy']]), (g['Incident'], COL[g['Incident']]),
             (g['max'], {'S1': R, 'S2': R, 'S3': A, 'S4': G, '-': G}[g['max']]),
             (act, R if act in ('K1', 'K2') else A if act == 'K0' else G), (ov, COL[ov])]
    for j, (t, c) in enumerate(cells):
        x = lw + cw * j
        ax.add_patch(Rectangle((x, y), cw, rh, fc=c, ec='white', lw=0.8))
        ax.text(x + cw / 2, y + rh / 2, t, ha='center', va='center', fontsize=7, weight='bold', color='black' if j == 0 else 'white')
fig.text(0.0, 0.975, 'Internal FID dashboard at request 25,000', fontsize=8, weight='bold')
save('internal_dashboard')

# ------------------------------------------------ 2. public transparency page
pub = snap['public']
fig = plt.figure(figsize=(CW, 3.6))
ax = fig.add_axes([0, 0.05, 1, 0.86]); ax.axis('off'); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
items = sorted(pub.items()); rh = 1 / (len(items) + 1)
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
fig.text(0.0, 0.955, 'Public AI status page (no personal data)', fontsize=8, weight='bold')
fig.text(0.0, 0.0, '*Significant (S1 or S2) issues in the reporting period', fontsize=6.5, color='#455A64')
save('public_status')

# ------------------------------------------------ 3. results chart
fig, (a1, a2) = plt.subplots(1, 2, figsize=(CW, 2.4), gridspec_kw={'wspace': 0.6})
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
box(ax, 0.0, 0.02, 0.31, 0.15, 'Internal\ndashboard', '#E8F5E9', fs=7)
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
phone(rows[0] + .01, H, '1. User asks the AI feature')
bubble(0.17, rows[0] + 0.15, 0.35, 0.042, 'Summarize my ticket', '#BBDEFB')
bubble(0.012, rows[0] + 0.06, 0.505, 0.075, 'AI draft (never shown):\n"...contact bob@example.com"', '#FFEBEE', c='#B71C1C', st='italic')
ax.text(0.265, rows[0] + 0.033, 'Blocked before delivery', ha='center', fontsize=7, weight='bold', color='#C62828')
side(rows[0] + 0.035, [('Behind the scenes', True), ('Guard on CX-CHAT-0012', False), ("finds another user's e-mail:", False), ('PRIV-XUSER, severity S1', False)], '#FFF8E1')
phone(rows[1] + .01, H, '2. What the user sees')
bubble(0.17, rows[1] + 0.15, 0.35, 0.042, 'Summarize my ticket', '#BBDEFB')
bubble(0.012, rows[1] + 0.05, 0.505, 0.085, "I can't complete that request\nright now. The issue has been\nlogged for review.", '#ECEFF1')
side(rows[1] + 0.035, [('Within seconds', True), ('Dashboard cell turns Red;', False), ('owner, product, privacy,', False), ('compliance, legal notified', False)], '#FFEBEE')
phone(rows[2] + .01, H, '3. Next user, same feature')
bubble(0.012, rows[2] + 0.1, 0.505, 0.075, 'Chat summaries is temporarily\nunavailable while we review\nan issue.', '#FFF3E0')
ax.text(0.03, rows[2] + 0.05, 'Other features keep working', fontsize=6.8, color='#2E7D32', weight='bold')
side(rows[2] + 0.035, [('Public status page', True), ('Chat summaries:', False), ('Temporarily disabled', True, '#C62828'), ('(no personal data shown)', False)], '#E3F2FD')
phone(rows[3] + .01, H, '4. After the fix')
bubble(0.17, rows[3] + 0.15, 0.35, 0.042, 'Summarize my ticket', '#BBDEFB')
bubble(0.012, rows[3] + 0.06, 0.505, 0.075, 'Your ticket is about a billing\nquestion; a refund was issued.', '#E8F5E9')
side(rows[3] + 0.035, [('Resolution', True), ('Root cause fixed; approver', False), ('re-enables the feature;', False), ('status: Operational', True, '#2E7D32')], '#E8F5E9')
for y in rows[:3]: ar(ax, 0.265, y + 0.01, 0.265, y - 0.004)
save('user_journey')
print('rendered')
