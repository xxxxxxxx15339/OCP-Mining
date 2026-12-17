from common import *
L=json.loads((HERE/'lock.json').read_text()); assert all(sha(HERE/n)==L[n] for n in('plan.json','predictions_before_opening_cs.csv'))
assert not (HERE/'results.csv').exists(),'one-time test already run'
w=book('Data_to_Complete_hackathon.xlsx')['Hist Cs_']
col={w.cell(2,k).value.strftime('%Y-%m'):k for k in range(3,w.max_column+1) if isinstance(w.cell(2,k).value,date)}
def cs(m):
    o=[]; ex=[]
    for j in range(3,11):
        c=f'Client{j-2:02}_Axe01'; assert [w.cell(r,1).value for r in(j,j+8,j+18)]==[c]*3
        p,a,q=[w.cell(r,col[m]).value for r in(j,j+8,j+18)]
        if num(p) and p>0 and num(a) and a>=0:
            assert num(q) and abs(a/p-q)<=1e-12,(m,c,'unreconciled'); o.append(a/p)
        else: ex.append(c)
    return st.fmean(o),len(o),ex
dev={}
for x in csv.DictReader(open(R/'day6-run/extended_predictions.csv')): dev[x['month']]=float(x['actual'])
gap=max(abs(cs(m)[0]-v) for m,v in dev.items()); print('2022-23 Cs replay gap',gap); assert gap<1e-9
hist=[cs(m)[0] for m in DEV]; base=st.fmean(hist)
P=list(csv.DictReader(open(HERE/'predictions_before_opening_cs.csv'))); out=[]
for r in P:
    v,n,ex=cs(r['month']); ew=sum(h*.5**i for i,h in enumerate(reversed(hist)))/sum(.5**i for i in range(len(hist)))
    out.append({'month':r['month'],'real':v,'clients':n,**{k:float(r[k]) for k in('Ridge_B','Ridge_A','PCR_G9','Ridge_D','Old_E','OCP')},'past_mean':base,'recent_cs':ew}); hist.append(v)
    if ex: print(r['month'],'excluded',ex)
with open(HERE/'results.csv','w',newline='') as f: q=csv.DictWriter(f,out[0]); q.writeheader(); q.writerows(out)
def score(rs,t):
    print(t,'n',len(rs),'mean real',round(st.fmean(r['real'] for r in rs),5))
    for k in('Ridge_B','OCP','Ridge_A','PCR_G9','Ridge_D','Old_E','past_mean','recent_cs'):
        e=[r[k]-r['real'] for r in rs]; a=list(map(abs,e))
        print(f"  {k:10} MAE {st.fmean(a):.5f} err% {100*st.fmean(a)/st.fmean(r['real'] for r in rs):.3f} bias {st.fmean(e):+.5f} max% {100*max(x/r['real'] for x,r in zip(a,rs)):.2f} in.5% {sum(x/r['real']<=.005 for x,r in zip(a,rs))} beatsOCP {sum(x<abs(r['OCP']-r['real']) for x,r in zip(a,rs))}")
for r in out: print(r['month'],r['clients'],*(f"{r[k]:.4f}" for k in('real','Ridge_B','OCP','past_mean','recent_cs')))
score(out,'ALL 11'); score(out[1:],'WITHOUT JAN')
b=[r['OCP']-r['real'] for r in out]; m=st.fmean(b); print('OCP bias-removed MAE',st.fmean(abs(x-m) for x in b)); b=[r['Ridge_B']-r['real'] for r in out]; m=st.fmean(b); print('RidgeB bias-removed',st.fmean(abs(x-m) for x in b))
