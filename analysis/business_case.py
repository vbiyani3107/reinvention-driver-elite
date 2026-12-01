"""Business case: investment, run cost, value and break-even, by phase. Writes docs/business-case.md.

Python 3, standard library only. Every input is in the INPUTS block or read from the Appendix A CSVs;
change an input and re-run to regenerate the document.
"""
import csv, os, statistics as st
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data', 'appendix-sample-data')
OUT = os.path.join(HERE, '..', 'docs', 'business-case.md')
L = lambda n: list(csv.DictReader(open(os.path.join(DATA, n), encoding='utf-8-sig')))

# ---------------------------------------------------------------- INPUTS
RATE = 100.0            # Accenture loaded cost, EUR per person-hour
MULT = 1.67             # multiplier on Accenture human hours (not on Azure or the AI model)
H_WEEK, H_YEAR = 40, 1720
NEX_RATE = 85.0         # Nexlara seller/approver loaded cost per hour (playbook calculator default)
APPR_H_PER_LOOP = 1.5   # approver hours per approval loop (playbook calculator default)
RAMP_WEEKS = 13         # adoption ramp 0 -> 100% after each go-live
ARR_LAG_WEEKS = 13      # protected ARR shows up one quarter after go-live (deals must close first)
RISK = 0.6              # risk-adjusted view the brief asks for
PLAYBOOK_DEALS = 3000   # playbook calculator placeholder
ARR_FY24, ARR_GROWTH = 620e6, 110e6   # brief section 2 and 7
AZ_BUILD_MONTH = 1000   # non-production Azure during the build

ROLES = ['Pod Lead / Change Lead', 'Process FDE / Value Architect', 'Platform Architect', 'Full-Stack FDE 1',
         'Full-Stack FDE 2', 'D365 / Power Platform engineer', 'QA and AI evaluation engineer',
         'Change and training analyst', 'Full-Stack FDE 3', 'Security and Responsible AI (part-time)']

# start week (week 0 = day 0 of the playbook's Wave 1), build weeks, FTE per role, and once live:
# run FTE, Azure EUR/month, AI model EUR/deal, value levers per deal, share of protected ARR, region coverage
PHASES = [
    dict(key='P0', name='P0 Mobilise', days='−14 to 0', start=-2, weeks=2,
         scope='Environments (D365, Azure, Foundry), security approval, rule-set sign-off with Finance',
         fte=[1, 1, 1, 1, 1, .5, 0, 0, 0, .25], live=None),
    dict(key='P1a', name='P1a Wave 1: quick wins', days='0 to 28', start=0, weeks=4,
         scope='Read-only pre-check on CPQ data, plain-language DHI flags with the fix, reason required on every rejection',
         fte=[1, 1, .75, 1, 1, .5, .5, .25, 0, .25],
         live=dict(state='After Wave 1 (DACH, read-only)', run=.25, az=800, llm=.30,
                   fbs=80, ae=1.0, loops=.8, arr=.40, dach_only=True)),
    dict(key='P1b', name='P1b Wave 2: Day-90 build', days='28 to 84', start=4, weeks=8,
         scope='Capture agent (offer to quote), Routing and auto-approve, D365 write-back, Teams chat, audit log, offline approvals',
         fte=[1, 1, 1, 1, 1, 1, 1, .5, 0, .25],
         live=dict(state='After Day 90 (Phase 1, DACH)', run=1.0, az=1800, llm=1.00,
                   fbs=110, ae=2.0, loops=.2, arr=.25, dach_only=True)),
    dict(key='P2', name='P2 Next 90', days='84 to 175', start=12, weeks=13,
         scope='Approver assistant (Mia), Finance and CRO screens, Renewal agent, re-approve only what changed, rollout to all regions',
         fte=[1, 1, .75, 1, 1, 1, 1, 1, 1, .25],
         live=dict(state='After Next 90 (all regions, Mia, renewals)', run=1.5, az=2300, llm=2.00,
                   fbs=30, ae=.5, loops=.3, arr=.30, dach_only=False)),
    dict(key='P3', name='P3 After day 180', days='175 to 266', start=25, weeks=13,
         scope='T&C agent, Contract agent (post-approval change without full re-approval)',
         fte=[.75, .75, .5, 1, 1, 1, 1, .75, 1, .25],
         live=dict(state='Full scope', run=1.75, az=2600, llm=3.00,
                   fbs=10, ae=.4, loops=0, arr=.05, dach_only=False)),
]
AZURE = [('Orchestrator and API', 'Container Apps / Foundry hosted agent', 250), ('Deal store and audit log', 'Azure SQL Database', 450),
         ('Rules tool', 'Azure Functions (Premium)', 150), ('Policy Q&A search', 'Azure AI Search (S1)', 230),
         ('Web app', 'Static Web Apps', 10), ('API gateway', 'API Management (Basic v2)', 140),
         ('Monitoring', 'Application Insights + Log Analytics', 200), ('Networking', 'VNet and private endpoints', 100),
         ('Security', 'Key Vault, Defender for Cloud, backup', 120), ('Non-production', 'Dev and test environments', 500),
         ('Contingency and evaluation', 'Content safety, Foundry evaluations', 450)]

# ---------------------------------------------------------------- FROM THE DATA
o, q = L('opportunity_pipeline.csv'), L('quote_header.csv')
k = {r['metric_name']: r for r in L('kpi_benchmarks.csv')}
kv = lambda name, col: float(k[name][col])
FBS_NOW, FBS_TGT = kv('FBS Cost per Quote', 'nexlara_current'), kv('FBS Cost per Quote', 'nexlara_target')
AE_NOW, AE_TGT = kv('AE Time Spent on Quote Administration', 'nexlara_current'), kv('AE Time Spent on Quote Administration', 'nexlara_target')
RS_NOW, RS_TGT = kv('Median Re-submissions per Quote', 'nexlara_current'), kv('Median Re-submissions per Quote', 'nexlara_target')
ARR_RISK_NOW = kv('ARR at Risk from Approval-Related Delays (Estimated)', 'nexlara_current')
ARR_RISK_TGT = kv('ARR at Risk from Approval-Related Delays (Estimated)', 'nexlara_target')
ARR_FULL = ARR_RISK_NOW - ARR_RISK_TGT

subs = sorted(date.fromisoformat(r['submission_date']) for r in q if r['submission_date'])
span_days = (subs[-1] - subs[0]).days
runrate = len(subs) / span_days * 365
opp_acv = [float(r['estimated_acv_eur']) for r in o]
mean_acv, mean_years = st.mean(opp_acv), st.mean(int(r['contract_years']) for r in o)
acv_per_year = ARR_FY24 / mean_years + ARR_GROWTH
arr_method = acv_per_year / mean_acv
CASE_DEALS = int(round(arr_method / 50.0) * 50)
DACH = sum(float(r['estimated_acv_eur']) for r in o if r['geography'] == 'DACH') / sum(opp_acv)
DACH = round(DACH, 2)

# lever totals must equal the brief's current -> target gaps
assert abs(sum(p['live']['fbs'] for p in PHASES if p['live']) - (FBS_NOW - FBS_TGT)) < 1e-9
assert abs(sum(p['live']['ae'] for p in PHASES if p['live']) - (AE_NOW - AE_TGT)) < 1e-9
assert abs(sum(p['live']['loops'] for p in PHASES if p['live']) - (RS_NOW - RS_TGT)) < 1e-9
assert abs(sum(p['live']['arr'] for p in PHASES if p['live']) - 1) < 1e-9
assert sum(c for _, _, c in AZURE) == PHASES[-1]['live']['az']

# ---------------------------------------------------------------- MODEL
LIVE = [p for p in PHASES if p['live']]
golive = lambda p: p['start'] + p['weeks']
eff_per_deal = lambda lv: lv['fbs'] + lv['ae'] * NEX_RATE + lv['loops'] * APPR_H_PER_LOOP * NEX_RATE
build_hours = lambda p: sum(p['fte']) * p['weeks'] * H_WEEK
build_az = lambda p: AZ_BUILD_MONTH * p['weeks'] * 12 / 52
invest = lambda p, m: build_hours(p) * RATE * m + build_az(p)


def coverage(lv, all_regions):
    return 1.0 if (all_regions or not lv['dach_only']) else DACH


def run_month(lv, deals, m):
    cov = DACH if lv['dach_only'] else 1.0
    people = lv['run'] * H_YEAR / 12 * RATE * m
    llm = deals * cov / 12 * lv['llm']
    return people, lv['az'], llm, people + lv['az'] + llm


def simulate(deals, m, use_arr, risk, horizon_weeks):
    """Weekly cash view from week -2. Returns (break-even week from day -14 or None, cost, value)."""
    cost = val = 0.0
    be = None
    for w in range(-2, horizon_weeks - 2):
        c = sum(invest(p, m) / p['weeks'] for p in PHASES if p['start'] <= w < golive(p))
        live = [p for p in LIVE if w >= golive(p)]
        v = 0.0
        if live:
            c += run_month(live[-1]['live'], deals, m)[3] * 12 / 52
            all_regions = any(not p['live']['dach_only'] for p in live)
            for p in live:
                lv, g = p['live'], golive(p)
                cov = coverage(lv, all_regions)
                v += deals / 52 * cov * eff_per_deal(lv) * min(1.0, (w - g + 1) / RAMP_WEEKS)
                if use_arr and w >= g + ARR_LAG_WEEKS:
                    v += ARR_FULL / 52 * cov * lv['arr'] * min(1.0, (w - g - ARR_LAG_WEEKS + 1) / RAMP_WEEKS)
        cost += c
        val += v * risk
        if be is None and val >= cost and val > 0:
            be = w + 2 + 1
    return be, cost, val


def standalone(p, deals, m):
    """Phase investment / net yearly value of that phase at full run-rate. P2 also carries the rollout of Wave 1 and 2."""
    i = PHASES.index(p)
    inv = invest(p, m) + (invest(PHASES[0], m) if p['key'] == 'P1a' else 0)
    lv = p['live']
    cov = DACH if lv['dach_only'] else 1.0
    eff = deals * cov * eff_per_deal(lv)
    arr = ARR_FULL * cov * lv['arr']
    if p['key'] == 'P2':
        for x in LIVE[:2]:
            eff += deals * (1 - DACH) * eff_per_deal(x['live'])
            arr += ARR_FULL * (1 - DACH) * x['live']['arr']
    prev = PHASES[i - 1]['live']
    run_inc = (run_month(lv, deals, m)[3] - (run_month(prev, deals, m)[3] if prev else 0)) * 12
    return inv, eff, arr, run_inc


# ---------------------------------------------------------------- FORMAT
E = lambda x: ('−€' if x < 0 else '€') + f'{abs(x):,.0f}'
M = lambda x: f'{x:,.1f} months'
def be_txt(be, horizon):
    return f'Not within {horizon // 52} years' if be is None else f'Month {be / (52 / 12):.1f}'
def months_or_never(inv, net):
    if net <= 0:
        return 'Never'
    mo = inv / net * 12
    return 'Over 10 years' if mo > 120 else M(mo)
def table(head, rows):
    out = ['| ' + ' | '.join(head) + ' |', '|' + '|'.join('---' for _ in head) + '|']
    out += ['| ' + ' | '.join(str(c) for c in r) + ' |' for r in rows]
    return '\n'.join(out)
B = lambda s: f'**{s}**'

doc = []
w = doc.append
HZ = 260

tot_h = sum(build_hours(p) for p in PHASES)
inv_b, inv_m = sum(invest(p, 1) for p in PHASES), sum(invest(p, MULT) for p in PHASES)
full = PHASES[-1]['live']
run_y = {(d, m): run_month(full, d, m)[3] * 12 for d in (CASE_DEALS, PLAYBOOK_DEALS) for m in (1, MULT)}
be = {(a, d, m, r): simulate(d, m, a, r, HZ)[0] for a in (False, True) for d in (CASE_DEALS, PLAYBOOK_DEALS)
      for m in (1, MULT) for r in (1, RISK)}

w('# Reinvention Driver Elite: business case (investment, run cost, break-even)\n')
w('Generated by `analysis/business_case.py` from the Appendix A data and the inputs at the top of that script. '
  'Do not edit the numbers here; change the inputs and re-run `python3 analysis/business_case.py`.\n')
w('Case data volume: **%d deals a year**. Accenture rate: **€%.0f per person-hour**, shown both as is and with a **×%.2f** multiplier on human hours.\n'
  % (CASE_DEALS, RATE, MULT))

w('## 1. Summary\n')
w(table(['Item', f'At €{RATE:.0f}/h', f'With ×{MULT}'], [
    [B('Investment to build (all phases, %d weeks)' % sum(p['weeks'] for p in PHASES)), B(E(inv_b)), B(E(inv_m))],
    [f'Run cost per year, full scope, {CASE_DEALS:,} deals', E(run_y[CASE_DEALS, 1]), E(run_y[CASE_DEALS, MULT])],
    [f'Run cost per year, full scope, {PLAYBOOK_DEALS:,} deals', E(run_y[PLAYBOOK_DEALS, 1]), E(run_y[PLAYBOOK_DEALS, MULT])],
    [B(f'Break-even, case data ({CASE_DEALS:,} deals), efficiency + protected ARR'), B(be_txt(be[True, CASE_DEALS, 1, 1], HZ)), B(be_txt(be[True, CASE_DEALS, MULT, 1], HZ))],
    [f'Break-even, case data ({CASE_DEALS:,} deals), efficiency savings only', be_txt(be[False, CASE_DEALS, 1, 1], HZ), be_txt(be[False, CASE_DEALS, MULT, 1], HZ)],
    [f'Break-even, playbook volume ({PLAYBOOK_DEALS:,} deals), efficiency + protected ARR', be_txt(be[True, PLAYBOOK_DEALS, 1, 1], HZ), be_txt(be[True, PLAYBOOK_DEALS, MULT, 1], HZ)],
    [f'Break-even, playbook volume ({PLAYBOOK_DEALS:,} deals), efficiency savings only', be_txt(be[False, PLAYBOOK_DEALS, 1, 1], HZ), be_txt(be[False, PLAYBOOK_DEALS, MULT, 1], HZ)],
]))
w('\nBreak-even months are counted from the start of mobilisation (day −14).\n')

w('## 2. Investment and timeline by phase\n')
rows = []
for p in PHASES:
    gl = '—' if not p['live'] else f"Day {golive(p) * 7} (week {golive(p)})"
    rows.append([p['name'], p['scope'], p['days'], gl, f"{sum(p['fte']):.2f}", f"{build_hours(p):,.0f}", E(invest(p, 1)), E(invest(p, MULT))])
rows.append([B('Total'), '', '', '', '', B(f'{tot_h:,.0f}'), B(E(inv_b)), B(E(inv_m))])
w(table(['Phase', 'Scope', 'Build days', 'Goes live', 'Team (FTE)', 'Hours', f'Investment at €{RATE:.0f}/h', f'Investment ×{MULT}'], rows))
w('\nInvestment includes %s of non-production Azure during the build. Day 0 is the start of Wave 1, as in the playbook.\n'
  % E(sum(build_az(p) for p in PHASES)))

w('## 3. Team allocation by phase (FTE)\n')
rows = []
for i, r in enumerate(ROLES):
    h = sum(p['fte'][i] * p['weeks'] * H_WEEK for p in PHASES)
    rows.append([r] + [(f"{p['fte'][i]:.2f}" if p['fte'][i] else '—') for p in PHASES] + [f'{h:,.0f}', E(h * RATE), E(h * RATE * MULT)])
rows.append([B('Total')] + [B(f"{sum(p['fte']):.2f}") for p in PHASES] + [B(f'{tot_h:,.0f}'), B(E(tot_h * RATE)), B(E(tot_h * RATE * MULT))])
w(table(['Role'] + [p['key'] for p in PHASES] + ['Hours', f'At €{RATE:.0f}/h', f'×{MULT}'], rows))
w('\nPeople cost only; section 2 adds non-production Azure. Roles 1–5 are the RDE Pod 1 roster (`docs/team/rde-pod-roster.md`). Roles 6–10 are added for a production build.\n')

w('## 4. Run cost per month once each phase is live\n')
rows = []
for p in LIVE:
    lv = p['live']
    a, b = run_month(lv, CASE_DEALS, 1), run_month(lv, PLAYBOOK_DEALS, 1)
    am, bm = run_month(lv, CASE_DEALS, MULT), run_month(lv, PLAYBOOK_DEALS, MULT)
    rows.append([lv['state'], f"{lv['run']:.2f}", f"{lv['run'] * H_YEAR / 12:,.0f}", E(a[0]), E(am[0]), E(lv['az']),
                 f'{E(a[2])} / {E(b[2])}', f'{E(a[3])} / {E(b[3])}', f'{E(am[3])} / {E(bm[3])}'])
w(table(['Live state', 'Run team (FTE)', 'Hours per month', f'People at €{RATE:.0f}/h', f'People ×{MULT}', 'Azure',
         f'AI model ({CASE_DEALS:,} / {PLAYBOOK_DEALS:,} deals)', f'Total at €{RATE:.0f}/h ({CASE_DEALS:,} / {PLAYBOOK_DEALS:,})',
         f'Total ×{MULT} ({CASE_DEALS:,} / {PLAYBOOK_DEALS:,})'], rows))
w('\nThe run team covers support, rule-set changes for Finance, AI model evaluation and upgrades, regression testing on D365 releases, and security patching. '
  'Wave 1 and Wave 2 run for DACH only, so the AI model cost covers %.0f%% of deals until Next 90.\n' % (DACH * 100))

w('## 5. Run cost per year and per deal (full scope)\n')
rows = []
for d in (CASE_DEALS, PLAYBOOK_DEALS):
    for m, lab in ((1, f'€{RATE:.0f}/h'), (MULT, f'×{MULT}')):
        y = run_y[d, m]
        rows.append([f'{d:,}', lab, E(y), E(y / d)])
w(table(['Deals per year', 'Rate', 'Run cost per year', 'Run cost per deal'], rows))
w('')

w('## 6. Azure run cost per month (full scope)\n')
w(table(['Component', 'Service', 'Per month'], [[a, b, E(c)] for a, b, c in AZURE] + [[B('Total'), '', B(E(sum(c for _, _, c in AZURE)))]]))
w('')

w('## 7. Deal volume used for break-even (rechecked against the data)\n')
w(table(['Scenario', 'Deals per year', 'How it is derived'], [
    [B('Case data (primary)'), B(f'{CASE_DEALS:,}'),
     f'€{ARR_FY24 / 1e6:.0f}M ARR renewing over a {mean_years:.2f}-year average term (opportunity_pipeline.csv) plus €{ARR_GROWTH / 1e6:.0f}M growth = '
     f'€{acv_per_year / 1e6:.0f}M ACV a year, ÷ €{mean_acv / 1e6:.2f}M average opportunity ACV = {arr_method:.0f}'],
    ['Cross-check', f'{runrate:.0f}', f'quote_header.csv run-rate: {len(subs)} submissions from {subs[0]:%d %b %Y} to {subs[-1]:%d %b %Y} ({span_days} days)'],
    ['Playbook placeholder', f'{PLAYBOOK_DEALS:,}', 'Calculator default in the playbook; the brief gives no deal volume'],
]))
w('\nDACH share of ACV in the pipeline: **%.0f%%**.\n' % (DACH * 100))

w('## 8. Value levers by phase (per deal, at full adoption)\n')
lab = lambda x, f: f(x) if x else '—'
w(table(['Lever (brief KPI, kpi_benchmarks.csv)'] + [p['name'] for p in LIVE] + ['Total'], [
    [f'Support (FBS) cost avoided (€{FBS_NOW:.0f} → €{FBS_TGT:.0f} per quote)'] + [lab(p['live']['fbs'], E) for p in LIVE] + [E(FBS_NOW - FBS_TGT)],
    [f'Seller admin hours returned ({AE_NOW} h → {AE_TGT} h)'] + [lab(p['live']['ae'], lambda x: f'{x:.1f} h') for p in LIVE] + [f'{AE_NOW - AE_TGT:.1f} h'],
    [f'Approval loops avoided (re-submissions {RS_NOW} → {RS_TGT})'] + [lab(p['live']['loops'], lambda x: f'{x:.1f}') for p in LIVE] + [f'{RS_NOW - RS_TGT:.1f}'],
    [B('Efficiency value per deal')] + [B(E(eff_per_deal(p['live']))) for p in LIVE] + [B(E(sum(eff_per_deal(p['live']) for p in LIVE)))],
    [f'Share of protected ARR (€{ARR_RISK_NOW / 1e6:.0f}M → €{ARR_RISK_TGT / 1e6:.0f}M = €{ARR_FULL / 1e6:.0f}M a year)'] + [f"{p['live']['arr'] * 100:.0f}%" for p in LIVE] + ['100%'],
    ['Region coverage when live'] + [f'DACH ({DACH * 100:.0f}%)' if p['live']['dach_only'] else 'All regions' for p in LIVE] + ['—'],
]))
w(f'\nSeller and approver hours are valued at €{NEX_RATE:.0f}/h, approver time at {APPR_H_PER_LOOP} h per loop. '
  'Seller and approver hours are capacity returned to selling, not a cash saving.\n')

w('## 9. Annual value at full run-rate, by phase\n')
rows, te = [], {CASE_DEALS: 0, PLAYBOOK_DEALS: 0}
ta = 0
for p in LIVE:
    _, e1, a1, _ = standalone(p, CASE_DEALS, 1)
    _, e2, _, _ = standalone(p, PLAYBOOK_DEALS, 1)
    te[CASE_DEALS] += e1; te[PLAYBOOK_DEALS] += e2; ta += a1
    nm = p['name'] + (' (adds Wave 1 and 2 in other regions)' if p['key'] == 'P2' else ' (DACH)' if p['live']['dach_only'] else '')
    rows.append([nm, E(e1), E(e2), E(a1)])
rows.append([B('Total'), B(E(te[CASE_DEALS])), B(E(te[PLAYBOOK_DEALS])), B(E(ta))])
w(table(['Phase', f'Efficiency per year ({CASE_DEALS} deals)', f'Efficiency per year ({PLAYBOOK_DEALS:,} deals)', 'Protected ARR per year'], rows))
w('')

w('## 10. Break-even by phase (phase investment ÷ net yearly value of that phase)\n')
for d, title in ((CASE_DEALS, f'Case data: {CASE_DEALS} deals a year'), (PLAYBOOK_DEALS, f'Playbook volume: {PLAYBOOK_DEALS:,} deals a year')):
    w(f'**{title}**\n')
    rows = []
    for p in LIVE:
        i1, e, a, r1 = standalone(p, d, 1)
        im, _, _, rm = standalone(p, d, MULT)
        nm = 'P0 + P1a Wave 1' if p['key'] == 'P1a' else p['name']
        rows.append([nm, E(i1), E(im), months_or_never(i1, e - r1), months_or_never(im, e - rm),
                     months_or_never(i1, e + a - r1), months_or_never(im, e + a - rm)])
    w(table(['Phase', f'Investment at €{RATE:.0f}/h', f'Investment ×{MULT}', f'Efficiency only, €{RATE:.0f}/h', f'Efficiency only, ×{MULT}',
             f'With protected ARR, €{RATE:.0f}/h', f'With protected ARR, ×{MULT}'], rows))
    w('')
w('Months are counted from the phase going live at full adoption. They leave out the ramp-up and the ARR lag, which section 11 includes. '
  '"Net" subtracts the extra run cost the phase adds.\n')

w(f'## 11. Programme break-even (cumulative from day −14, with a {RAMP_WEEKS}-week adoption ramp and a {ARR_LAG_WEEKS}-week lag before protected ARR shows up)\n')
rows = []
for a, an in ((False, 'Efficiency only'), (True, 'Efficiency + protected ARR')):
    for d in (CASE_DEALS, PLAYBOOK_DEALS):
        cells = [be_txt(be[a, d, m, r], HZ) for m in (1, MULT) for r in (1, RISK)]
        if a and d == CASE_DEALS:
            cells = [B(c) for c in cells]
        rows.append([B(an) if a and d == CASE_DEALS else an, B(f'{d:,}') if a and d == CASE_DEALS else f'{d:,}'] + cells)
w(table(['Value basis', 'Deals per year', f'€{RATE:.0f}/h, 100% value', f'€{RATE:.0f}/h, {RISK * 100:.0f}% value',
         f'×{MULT}, 100% value', f'×{MULT}, {RISK * 100:.0f}% value'], rows))
w('')

w('## 12. Steady-state year (full scope, 100% value)\n')
rows = []
for d in (CASE_DEALS, PLAYBOOK_DEALS):
    eff = d * sum(eff_per_deal(p['live']) for p in LIVE)
    for m, lb in ((1, f'€{RATE:.0f}/h'), (MULT, f'×{MULT}')):
        r = run_y[d, m]
        rows.append([f'{d:,}', lb, E(eff), E(ARR_FULL), E(r), E(eff - r), E(eff + ARR_FULL - r)])
w(table(['Deals per year', 'Rate', 'Efficiency value', 'Protected ARR', 'Run cost', 'Net, efficiency only', 'Net, with protected ARR'], rows))
w('')

w('## 13. Three-year view (build + run + ramp-up + ARR lag, from day −14)\n')
rows = []
for a, an in ((False, 'Efficiency only'), (True, 'Efficiency + protected ARR')):
    for d in (CASE_DEALS, PLAYBOOK_DEALS):
        for m, lb in ((1, f'€{RATE:.0f}/h'), (MULT, f'×{MULT}')):
            for r in (1, RISK):
                _, c, v = simulate(d, m, a, r, 156)
                rows.append([an, f'{d:,}', lb, f'{r * 100:.0f}%', E(c), E(v), E(v - c), f'{(v - c) / c * 100:,.0f}%'.replace('-', '−')])
w(table(['Value basis', 'Deals per year', 'Rate', 'Value captured', '3-year cost', '3-year value', 'Net', 'ROI'], rows))
w('')

w('## 14. Assumptions\n')
w(table(['Assumption', 'Value', 'Source'], [
    ['Accenture loaded cost rate', f'€{RATE:.0f} per person-hour', 'Given'],
    ['Multiplier', f'×{MULT} on Accenture human hours only (build and run); not on Azure or the AI model', 'Given'],
    ['If ×1.67 instead means a 1.67-FTE run team', f'{E(1.67 * H_YEAR * RATE)} a year of run people cost at €{RATE:.0f}/h', 'Alternative reading'],
    ['Hours', f'{H_WEEK} per week; {H_YEAR:,} per FTE-year (215 days × 8 h)', 'Standard'],
    ['Deal volume', f'{CASE_DEALS} a year (primary), {PLAYBOOK_DEALS:,} (comparison)', 'Section 7'],
    ['Nexlara seller and approver cost', f'€{NEX_RATE:.0f}/h; {APPR_H_PER_LOOP} approver h per loop', 'Playbook calculator defaults'],
    ['Value levers', 'Brief current → target gaps, split across phases by which wave moves which KPI', 'kpi_benchmarks.csv; playbook waves'],
    ['Protected ARR', f'€{ARR_FULL / 1e6:.0f}M a year, counted once, as revenue (no margin applied)', 'kpi_benchmarks.csv; management estimate, not audited'],
    ['Adoption ramp', f'{RAMP_WEEKS} weeks from 0% to 100% after each go-live', 'Assumption'],
    ['Protected ARR lag', f'{ARR_LAG_WEEKS} weeks after go-live before it starts ramping', 'Assumption: deals must close first'],
    ['Risk-adjusted view', f'{RISK * 100:.0f}% of value', 'Brief section 15'],
    ['AI model', 'GPT-4.1 class on Azure; €0.30–€3.00 per deal by phase, with headroom for retries and evaluations', 'Estimate'],
    ['Licences', 'D365, M365 and Teams already owned; Teams publishing through Foundry, not Copilot Studio', 'Brief section 9; design spec 4.3'],
    ['Contingency', f'None beyond the ×{MULT}', '—'],
]))
w('')

w('## 15. Not included\n')
w(table(['Item', 'Reason'], [
    ['Nexlara staff time (subject-matter experts, D365 admins, Legal, Finance)', 'Client-side cost'],
    ['Seller and approver training time', 'Opportunity cost'],
    ['New D365, Copilot or Power Platform licences', 'Assumed already licensed'],
    ['Renewal churn recovery on top of the protected ARR', 'The brief\'s €25M delay figure and €25M renewal churn figure are treated as the same money (playbook)'],
    ['Retiring the Pricing App, DMT and AskQ2C', 'Possible saving; their cost is not in the brief'],
]))
w('')

e_case = CASE_DEALS * sum(eff_per_deal(p['live']) for p in LIVE)
w('## 16. What the numbers say\n')
w(table(['Finding', 'Detail'], [
    ['Protected recurring revenue pays for this, not efficiency',
     f'At the case-data volume ({CASE_DEALS} deals) efficiency is {E(e_case)} a year, below the {E(run_y[CASE_DEALS, 1])} run cost'],
    ['With protected ARR it pays back within the first year',
     f'{be_txt(be[True, CASE_DEALS, 1, 1], HZ)} at €{RATE:.0f}/h; {be_txt(be[True, CASE_DEALS, MULT, RISK], HZ).lower()} in the worst case (×{MULT}, {RISK * 100:.0f}% value)'],
    ['Phases with the best return', 'P0 + Wave 1 and Next 90: each pays back within a month of full adoption once protected ARR is counted'],
    ['Weakest phase', 'P3 After day 180 (T&C and Contract): slowest payback with protected ARR, never on efficiency alone at case volume. A candidate to re-scope or defer'],
    ['Efficiency-only case needs volume', f'It breaks even only near the playbook volume ({PLAYBOOK_DEALS:,} deals): {be_txt(be[False, PLAYBOOK_DEALS, 1, 1], HZ)} at €{RATE:.0f}/h'],
    ['Biggest risk to the case', f'Whether leadership accepts the €{ARR_FULL / 1e6:.0f}M protected ARR. It is their own unaudited estimate, so the 30/60/90-day measures (first-pass rate, cycle time) must show it moving'],
]))
w('')

with open(OUT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(doc))
print('wrote', os.path.relpath(OUT, os.path.join(HERE, '..')))
print('case deals', CASE_DEALS, 'runrate', round(runrate), 'arr method', round(arr_method), 'DACH', DACH)
print('investment', round(inv_b), round(inv_m))
for key, v in be.items():
    print('break-even', key, v)
