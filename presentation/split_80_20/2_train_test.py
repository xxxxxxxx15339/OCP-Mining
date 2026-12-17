from common import *
import numpy as np
ALL=DEV+TEST; n_tr=38; TRAIN,HOLD=ALL[:n_tr],ALL[n_tr:]; C='ODSFLEQR'; GRID=[16,64,256,4,1,.1,512,1024,4096]
leg={r['source_column']:r['original_header'] for r in csv.DictReader(open(R/'day6-run/legend.csv'))}
it=iter(book('dataset_02.xlsx')['Sheet_02'].values); head=next(it); ix={c:head.index(leg[c]) for c in C}
rows=list(it); cnt=Counter(rows); by={m:[] for m in ALL}
for r in rows:
    m=month(r[0])
    if cnt[r]==1 and m in by: by[m].append(r)
w=book('Data_to_Complete_hackathon.xlsx')['Hist Cs_']
col={w.cell(2,k).value.strftime('%Y-%m'):k for k in range(3,w.max_column+1) if isinstance(w.cell(2,k).value,date)}
def data(clean):
    X=np.full((len(ALL),len(C)),np.nan)
    for j,c in enumerate(C):
        t=[r[ix[c]] for m in TRAIN for r in by[m] if num(r[ix[c]])]; md=st.median(t); s=1.4826*st.median(abs(v-md) for v in t)
        for i,m in enumerate(ALL):
            v=[r[ix[c]] for r in by[m] if num(r[ix[c]]) and (not clean or abs(r[ix[c]]-md)<=10*s)]
            if v: X[i,j]=st.fmean(v)
    y=np.zeros(len(ALL)); n=np.zeros(len(ALL)); L={m:[] for m in ALL}
    for j in range(3,11):
        p=lambda m:w.cell(j,col[m]).value
        md=st.median(p(m) for m in TRAIN if num(p(m)) and p(m)>0)
        for m in ALL:
            a=w.cell(j+8,col[m]).value
            if num(p(m)) and p(m)>0 and num(a) and (not clean or p(m)>=.3*md): L[m].append(a/p(m))
    for i,m in enumerate(ALL): y[i]=st.fmean(L[m]); n[i]=len(L[m])
    return X,y,n
def fit(X,y,n,lam):
    med=np.nanmedian(X,0); Z=np.where(np.isnan(X),med,X); c=Z.mean(0); s=Z.std(0); U=(Z-c)/s; W=n.mean()
    b=np.linalg.solve(W*U.T@U+lam*np.eye(U.shape[1]),W*U.T@(y-y.mean()))/s
    return y.mean()-c@b,b,med
pred=lambda f,X:f[0]+np.where(np.isnan(X),f[2],X)@f[1]
def choose(X,y,n):
    E=np.array([[abs(pred(fit(X[:i],y[:i],n[:i],l),X[i:i+1])[0]-y[i]) for l in GRID] for i in range(6,len(y))]).mean(0)
    return GRID[int(E.argmin())],dict(zip(GRID,E.round(6).tolist()))
X0,y0,n0=data(False)
# check: same code on the old 36 months must reproduce the saved Ridge_D equation
sn=json.load(open(R/'day6-run/snapshots.json'))['strict']['Ridge_D']; lam=choose(X0[:36],y0[:36],n0[:36])[0]; f=fit(X0[:36],y0[:36],n0[:36],lam)
g=max(abs(f[0]-sn['intercept']),*(abs(b-sn['slopes'][c]) for b,c in zip(f[1],C))); print('replay: penalty',lam,'saved',sn['parameter'],'max gap',g); assert str(lam)==sn['parameter'] and g<1e-9
A,B=98/56*.991*.98,98/96
def ocp(X): return ((A*X[:,1]-B*X[:,2])/X[:,0]*2.1852+B*32/(1270*.25))/.925
def rep(t,y,P):
    print(t,'mean real',y.mean().round(5))
    for k,p in P.items():
        e=p-y; print(f'  {k:14} MAE {abs(e).mean():.5f} err% {100*abs(e).mean()/y.mean():.3f} bias {e.mean():+.5f} max% {100*(abs(e)/y).max():.2f} within.5% {(abs(e)/y<=.005).sum()}/{len(y)} closer than OCP {(abs(e)<abs(P["OCP"]-y)).sum()}')
res={}
for name,cl in(('clean',True),('raw',False)):
    X,y,n=data(cl); lam,risk=choose(X[:n_tr],y[:n_tr],n[:n_tr]); f=fit(X[:n_tr],y[:n_tr],n[:n_tr],lam)
    P={'Ridge_D':pred(f,X[n_tr:]),'OCP':ocp(X[n_tr:]),'train_avg':np.full(len(HOLD),y[:n_tr].mean())}
    print('\n==',name,'penalty',lam,risk,'\nintercept',f[0],dict(zip(C,f[1])),'missing test',np.isnan(X[n_tr:]).sum(),'client values kept',n.sum())
    rep('TEST',y[n_tr:],P); rep('TRAIN fit',y[:n_tr],{'Ridge_D':pred(f,X[:n_tr]),'OCP':ocp(X[:n_tr])})
    if cl: rep('TEST vs raw real Cs',y0[n_tr:],P)
    res[name]={'penalty':lam,'intercept':f[0],'slopes':dict(zip(C,f[1].tolist())),'months':HOLD,'real':y[n_tr:].tolist(),**{k:v.tolist() for k,v in P.items()}}
    for i,m in enumerate(HOLD): print(m,int(n[n_tr+i]),*(f'{v:.4f}' for v in(y[n_tr+i],P['Ridge_D'][i],P['OCP'][i])))
(HERE/'results.json').write_text(json.dumps(res,indent=1))
