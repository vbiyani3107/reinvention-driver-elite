"""The three metrics the brief says must be derived, computed the way the data README describes."""
import sys, csv, statistics as st
from collections import defaultdict
import os
d = (sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'appendix-sample-data')) + '/'
L = lambda n: list(csv.DictReader(open(d + n, encoding='utf-8-sig')))
o, q, b = L('opportunity_pipeline.csv'), L('quote_header.csv'), L('bom_line_items.csv')

# 1. Revisions per opportunity: distinct quote_version per opp_id
vers = defaultdict(set)
for x in q: vers[x['opp_id']].add(x['quote_version'])
c = [len(v) for v in vers.values()]
print('1. revisions/opp: n=%d mean=%.2f median=%s max=%d' % (len(c), st.mean(c), st.median(c), max(c)))

# 2. Win rate: Closed Won / (Closed Won + Closed Lost), overall and by cut
cl = [x for x in o if x['opp_stage'] in ('Closed Won', 'Closed Lost')]
def wr(rows): return '%.0f%% (n=%d)' % (100 * sum(r['opp_stage'] == 'Closed Won' for r in rows) / len(rows), len(rows))
print('2. win rate overall', wr(cl))
for key in ('deal_motion', 'account_segment', 'geography'):
    g = defaultdict(list)
    for x in cl: g[x[key]].append(x)
    print('   by', key, {k: wr(v) for k, v in sorted(g.items())})

# 3. Average deal value: sum total_acv_eur per quote, joined to the opportunity, averaged by motion and product line
acv = defaultdict(float)
for x in b: acv[x['quote_id']] += float(x['total_acv_eur'])
opp = {x['opp_id']: x for x in o}
rows = [(opp[x['opp_id']]['deal_motion'], opp[x['opp_id']]['product_line'], acv[x['quote_id']]) for x in q if x['quote_id'] in acv and x['opp_id'] in opp]
for i, name in ((0, 'deal_motion'), (1, 'product_line')):
    g = defaultdict(list)
    for r in rows: g[r[i]].append(r[2])
    print('3. avg quote ACV by', name, {k: '€%dk (n=%d)' % (round(st.mean(v) / 1000), len(v)) for k, v in sorted(g.items())})
