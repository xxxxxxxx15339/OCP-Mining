from common import *
leg={r['source_column']:r['original_header'] for r in csv.DictReader(open(R/'day6-run/legend.csv'))}
w=book('dataset_02.xlsx'); it=iter(w['Sheet_02'].values); head=next(it); ix={c:head.index(h) for c,h in leg.items()}
rows=list(it); cnt=Counter(rows); by={}
for r in rows:
    m=month(r[0])
    if cnt[r]==1 and m in DEV+TEST: by.setdefault(m,[]).append(r)
def mean(m,c):
    v=[r[ix[c]] for r in by[m] if num(r[ix[c]])]; return (st.fmean(v),len(v)) if v else (None,0)
# loader must reproduce the saved 2021-2023 chemistry
D2=R/'day2-d6f10e0cf6bd432bb1508d709f613059/strict/engineered_features.csv'
nm={'O':'p2o5_proxy','D':'cao_proxy','S':'rock_so4_proxy'}
gap=0
for r in csv.DictReader(open(D2)):
    for c in 'ODSFLEQRJBM':
        v=r[nm.get(c,'anon_'+c)]; q=mean(r['month'][:7],c)[0]
        assert (q is None)==(v in('','nan')),(r['month'],c)
        if q is not None: gap=max(gap,abs(q-float(v)))
print('max chemistry replay gap 2021-23',gap); assert gap<1e-9
SN=json.load(open(R/'day6-run/snapshots.json'))['strict']; SN['PCR_G9']=json.load(open(R/'day6-run/candidate_equations.json'))['predictive_leader']
A,B=98/56*.991*.98,98/96
dev={x['month']:float(x['actual']) for x in csv.DictReader(open(R/'day6-run/extended_predictions.csv'))}
models=['Ridge_B','Ridge_A','PCR_G9','Ridge_D','Old_E']
plan={'window':TEST,'primary':'Ridge_B final equation (trained 2021-2023) vs OCP formula, Contractuelle settings, vs real monthly Cs',
'ocp':{'P2O5_divisor':2.1852,'S':32,'density':1270,'k':.25,'yield':.925},'secondary_models':models[1:],
'references':['fixed mean of the 36 development months','recent Cs history: EWMA alpha 0.5 adjusted on monthly means from 2021-01, updated monthly'],
'real_Cs':'equal mean over clients of ACS consumed / ACP produced, positive production, reconciled with workbook value within 1e-12',
'metrics':['mean absolute error','error % of mean real Cs','bias','largest % error','months within 0.5%','monthly wins'],
'rules':'no refit, no tuning, every month reported','equations':{m:{k:SN[m][k] for k in('intercept','slopes')} for m in models}}
(HERE/'plan.json').write_text(json.dumps(plan,indent=1))
out=[]
for m in TEST:
    x={c:mean(m,c) for c in 'ODSFLEQRJBM'}; r={'month':m,'assays':len(by[m])}; miss=[]
    val={}
    for c,(v,n) in x.items():
        if v is None: miss.append(c); v=SN['Old_E']['preprocessing'][c][0]
        val[c]=v
    for k in models: r[k]=SN[k]['intercept']+sum(b*val[c] for c,b in SN[k]['slopes'].items())
    r['OCP']=((A*val['D']-B*val['S'])/val['O']*2.1852+B*32/(1270*.25))/.925
    lo=SN['Ridge_B']['preprocessing']; r['z_RidgeB']=' '.join(f'{c}:{(val[c]-lo[c][1])/lo[c][2]:+.1f}' for c in 'ODSFL'); r['filled']=''.join(miss); out.append(r); print(r)
with open(HERE/'predictions_before_opening_cs.csv','w',newline='') as f:
    q=csv.DictWriter(f,out[0]); q.writeheader(); q.writerows(out)
(HERE/'lock.json').write_text(json.dumps({'locked_at':datetime.now().isoformat(timespec='seconds'),**{n:sha(HERE/n) for n in('plan.json','predictions_before_opening_cs.csv')}},indent=1))
print((HERE/'lock.json').read_text())
