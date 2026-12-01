import sys, csv, statistics as st
from collections import Counter, defaultdict
import os
d = (sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'appendix-sample-data')) + '/'
L=lambda n:list(csv.DictReader(open(d+n,encoding='utf-8-sig')))
q,o,b,f,e,r,s,k=[L(x) for x in ['quote_header.csv','opportunity_pipeline.csv','bom_line_items.csv','dhi_flags.csv','approval_events.csv','renewal_risk_signals.csv','sku_catalogue.csv','kpi_benchmarks.csv']]
T=lambda v:str(v).strip().upper()=='TRUE'
F=lambda v:float(v) if v not in ('',None) else None
m=lambda xs:round(st.mean(xs),2) if xs else None
for x in k: print(x['metric_name'],'|',x['nexlara_current'],'->',x['nexlara_target'],'| med',x['industry_benchmark_median'],'top',x['industry_benchmark_top_quartile'],x['unit'])
print('\nquote status',Counter(x['quote_status'] for x in q))
vo=defaultdict(set)
for x in q: vo[x['opp_id']].add(x['quote_version'])
vc=[len(v) for v in vo.values()]; print('opps with quotes',len(vc),'versions/opp mean',m(vc),'max',max(vc),'dist',Counter(vc),'max version no',max(int(x['quote_version']) for x in q))
print('rejection reasons',Counter(x['rejection_reason_code'] for x in q if x['rejection_reason_code']))
print('license quotes',Counter(x['license_model'] for x in q))
print('t&c',Counter(x['t_and_c_type'] for x in q))
ac=[F(x['approvals_count_this_version']) for x in q if x['approvals_count_this_version']]; print('approvals/version mean',m(ac),'median',st.median(ac),'max',max(ac))
for stt in ['Approved','Rejected','Submitted']:
  g=[x for x in q if x['quote_status']==stt]
  print(stt,len(g),'appr/ver',m([F(x['approvals_count_this_version']) for x in g if x['approvals_count_this_version']]),'days',m([F(x['days_in_approval']) for x in g if x['days_in_approval']]),'ml',m([F(x['ml_approval_score']) for x in g if x['ml_approval_score']]),'flags',m([F(x['dhi_flag_count']) for x in g if x['dhi_flag_count']]))
dec=[x for x in q if x['quote_status'] in('Approved','Rejected')]
v1=[x for x in dec if x['quote_version']=='1']; print('v1 decided',len(v1),'approved share',round(sum(x['quote_status']=='Approved' for x in v1)/len(v1),2))
for tc in set(x['t_and_c_type'] for x in dec):
  g=[x for x in dec if x['t_and_c_type']==tc]; print(' tc',tc,len(g),'appr',round(sum(x['quote_status']=='Approved' for x in g)/len(g),2))
hi=[x for x in dec if x['ml_approval_score'] and F(x['ml_approval_score'])>=0.8]; print('ml>=.8',len(hi),'approved',round(sum(x['quote_status']=='Approved' for x in hi)/len(hi),2))
lo=[x for x in dec if x['ml_approval_score'] and F(x['ml_approval_score'])<0.5]; print('ml<.5',len(lo),'approved',round(sum(x['quote_status']=='Approved' for x in lo)/max(1,len(lo)),2))
print('zero-flag rejected',sum(1 for x in dec if x['quote_status']=='Rejected' and x['dhi_flag_count']=='0'),'of',sum(x['quote_status']=='Rejected' for x in dec))
print('\nflags',Counter(x['flag_code'] for x in f).most_common())
print('sev',Counter(x['severity'] for x in f),'status',Counter(x['status'] for x in f))
ap={x['quote_id'] for x in q if x['quote_status']=='Approved'}
print('approved quotes w/ open or waived blocker',len({x['quote_id'] for x in f if x['severity']=='Blocker' and x['status'] in('Open','Waived') and x['quote_id'] in ap}),'of approved',len(ap))
print('flags with empty mitigation',sum(1 for x in f if not x['mitigation_comment']))
print('approver comment samples',Counter(x['approver_comment'] for x in f).most_common(6))
print('\nbom',len(b),'lep noncompl',sum(not T(x['is_lep_compliant']) for x in b),'auto',sum(T(x['is_auto_attached']) for x in b),'auto removal req',sum(T(x['is_auto_attached']) and T(x['auto_attach_removal_requested']) for x in b))
cons=[x for x in b if x['license_model'] in('Consumption','Subscription+Overage')]; print('cons/overage lines',len(cons),'no SSP',sum(not T(x['ssp_documented']) for x in cons))
print('lifecycle',Counter(x['product_lifecycle_status'] for x in b))
tot=sum(F(x['total_acv_eur']) for x in b); lm=defaultdict(float)
for x in b: lm[x['license_model']]+=F(x['total_acv_eur'])
print('acv share by license',{a:round(v/tot,2) for a,v in lm.items()},'total bom acv',round(tot))
print('\nevents',Counter(x['event_type'] for x in e)); print('roles',Counter(x['actor_role'] for x in e)); print('ooo',sum(T(x['approver_ooo_flag']) for x in e))
print('reject comments',Counter(x['comment_text'] for x in e if x['event_type']=='Rejected').most_common(8))
pa=Counter(x['quote_id'] for x in e if x['event_type'] in('Approved','Rejected','Escalated')); print('approver actions/quote mean',m(list(pa.values())),'max',max(pa.values()))
esc=Counter(x['comment_text'] for x in e if x['event_type']=='Escalated').most_common(5); print('escalations',esc)
print('\nstages',Counter(x['opp_stage'] for x in o))
cl=[x for x in o if x['opp_stage'] in('Closed Won','Closed Lost')]
def w(key):
  g=defaultdict(list)
  for x in cl: g[x[key]].append(x['opp_stage']=='Closed Won')
  return {a:(round(sum(v)/len(v),2),len(v)) for a,v in g.items()}
print('win overall',round(sum(x['opp_stage']=='Closed Won' for x in cl)/len(cl),2),len(cl)); print('motion',w('deal_motion')); print('seg',w('account_segment')); print('geo',w('geography'))
g=defaultdict(list)
for x in o: g[x['deal_motion']].append(F(x['estimated_acv_eur']))
print('est acv by motion',{a:round(st.mean(v)) for a,v in g.items()}, 'pipeline total',round(sum(F(x['estimated_acv_eur']) for x in o)))
print('fbs assigned',Counter(x['fbs_assigned'] for x in o))
hr=[x for x in r if F(x['renewal_risk_score'])>0.7]; nc=[x for x in hr if not T(x['cre_engagement_started'])]
print('\nrenewals',len(r),'hi risk',len(hr),'arr',round(sum(F(x['current_arr_eur']) for x in hr)),'hi risk no CRE',len(nc),'arr',round(sum(F(x['current_arr_eur']) for x in nc)),'total renew arr',round(sum(F(x['current_arr_eur']) for x in r)))
print('low adopt<0.4 & price inc>7',sum(1 for x in r if F(x['product_adoption_score'])<0.4 and F(x['price_increase_applied_pct'])>7))
print('skus',len(s),'pre-approved eligible',sum(T(x['pre_approved_config_eligible']) for x in s),'ssp missing',sum(1 for x in s if not x['ssp_published_eur']),'license',Counter(x['license_model'] for x in s),'lifecycle',Counter(x['product_lifecycle_status'] for x in s))
