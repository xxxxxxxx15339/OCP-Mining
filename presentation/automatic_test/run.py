"""Automatic evaluation: every choice (elements, penalty, cleaning) is made from training months only. Scored on raw Cs."""
from common import *
import numpy as np
ALL=DEV+TEST; N=len(ALL); C='ODSFLEQRJBM'
SETS={'A':'ODS','B':'ODSFL','C':'ODSEQR','D':'ODSFLEQR','E':C}; GRID=[.1,1,4,16,64,256,512,1024,4096]
CAND=[(s,l,c) for s in SETS for l in GRID for c in(0,1)]
leg={r['source_column']:r['original_header'] for r in csv.DictReader(open(R/'day6-run/legend.csv'))}
it=iter(book('dataset_02.xlsx')['Sheet_02'].values); head=next(it); ix={c:head.index(leg[c]) for c in C}
rows=list(it); cnt=Counter(rows); by={m:[] for m in ALL}
for r in rows:
    m=month(r[0])
    if cnt[r]==1 and m in by: by[m].append(r)
V=[[np.array([r[ix[c]] for r in by[m] if num(r[ix[c]])],float) for c in C] for m in ALL]
w=book('Data_to_Complete_hackathon.xlsx')['Hist Cs_']
col={w.cell(2,k).value.strftime('%Y-%m'):k for k in range(3,w.max_column+1) if isinstance(w.cell(2,k).value,date)}
Pd=np.full((N,8),np.nan); Cs=Pd.copy()
for i,m in enumerate(ALL):
    for j in range(8):
        p,a=w.cell(3+j,col[m]).value,w.cell(11+j,col[m]).value
        if num(p) and p>0 and num(a): Pd[i,j]=p; Cs[i,j]=a/p
Y=np.nanmean(Cs,1)
def data(tr,clean):
    X=np.full((N,len(C)),np.nan)
    for j in range(len(C)):
        t=np.concatenate([V[i][j] for i in tr]); md=np.median(t); s=1.4826*np.median(abs(t-md))
        for i in range(N):
            v=V[i][j]; v=v[abs(v-md)<=10*s] if clean and s>0 else v
            if len(v): X[i,j]=v.mean()
    if not clean: return X,Y
    c=np.where(Pd<.3*np.nanmedian(Pd[tr],0),np.nan,Cs); return X,np.nanmean(c,1)
def fits(X,y,tr,te):
    """predictions for test rows, every set and penalty"""
    out={}
    for s,f in SETS.items():
        A=X[:,[C.index(c) for c in f]]; T=A[tr]; med=np.nanmedian(T,0); B=np.where(np.isnan(A),med,A); c=B[tr].mean(0); sd=B[tr].std(0); sd[sd==0]=1
        U=(B-c)/sd; G=8*U[tr].T@U[tr]; q=8*U[tr].T@(y[tr]-y[tr].mean())
        for l in GRID: out[s,l]=y[tr].mean()+U[te]@np.linalg.solve(G+l*np.eye(len(f)),q)
    return out
Xraw=data(np.arange(N),0)[0]; a,b=98/56*.991*.98,98/96
OCP=((a*Xraw[:,1]-b*Xraw[:,2])/Xraw[:,0]*2.1852+b*32/(1270*.25))/.925
def allp(tr,te):
    o={}
    for c in(0,1):
        X,y=data(tr,c)
        for (s,l),p in fits(X,y,tr,te).items(): o[s,l,c]=p
    return np.array([o[k] for k in CAND])
def show(t,y,P):
    print(t,'months',len(y))
    for k,p in P.items():
        e=abs(p-y); print(f"  {k:22} avg err {100*e.mean()/y.mean():.3f}%  typical(median) {100*np.median(e/y):.3f}%  within .5% {(e/y<=.005).sum()}/{len(y)}  closer than OCP {(e<abs(P['OCP']-y)).sum()}")
# 1. walk forward
pr=np.full((N,len(CAND)),np.nan)
for i in range(6,N): pr[i]=allp(np.arange(i),np.array([i]))[:,0]
L=abs(pr-Y[:,None]); te=np.arange(12,N); ch={i:int(np.argmin(L[6:i].mean(0))) for i in te}
auto=np.array([pr[i,ch[i]] for i in te]); 
kD=[k for k,v in enumerate(CAND) if v[0]=='D']; D=np.array([pr[i,kD[int(np.argmin(L[6:i][:,kD].mean(0)))]] for i in te])
avg=np.array([Y[:i].mean() for i in te]); rec=np.array([np.average(Y[:i],weights=.5**np.arange(i)[::-1]) for i in te])
P={'Automatic':auto,'Auto, 8 elements (D)':D,'OCP':OCP[te],'Past average':avg,'Recent Cs':rec}
show('WALK-FORWARD 2022-01..2024-11',Y[te],P)
for yr in('2022','2023','2024'):
    q=np.array([ALL[i][:4]==yr for i in te]); show(yr,Y[te][q],{k:v[q] for k,v in P.items()})
print('choices',Counter(CAND[ch[i]] for i in te).most_common(8))
fin=CAND[int(np.argmin(L[6:].mean(0)))]; print('final choice using all months',fin)
with open(HERE/'walk_forward.csv','w',newline='') as f:
    q=csv.writer(f); q.writerow(['month','real',*P,'choice']); [q.writerow([ALL[i],Y[i],*(v[n] for v in P.values()),CAND[ch[i]]]) for n,i in enumerate(te)]
# 2. 200 random 80/20 splits, choices by 5-fold CV inside the 80%
rng=np.random.default_rng(0); rec=[]
for z in range(200):
    o=rng.permutation(N); tr,ts=np.sort(o[:38]),np.sort(o[38:]); e=np.zeros(len(CAND))
    for h in np.array_split(rng.permutation(tr),5): e+=abs(allp(np.setdiff1d(tr,h),h)-Y[h]).sum(1)
    k=int(e.argmin()); p=allp(tr,ts)[k]; y=Y[ts]; g=lambda v:100*abs(v-y).mean()/y.mean(); rec.append((g(p),g(OCP[ts]),g(np.full(9,Y[tr].mean())),CAND[k][0],CAND[k][2],ALL.index('2024-02') in ts))
A=np.array([r[:3] for r in rec]); print('\nRANDOM 80/20 x200: model / OCP / average'); print(' mean',A.mean(0).round(3),'median',np.median(A,0).round(3),'5-95%',np.percentile(A,[5,95],axis=0).round(3).tolist())
print(' beats OCP',(A[:,0]<A[:,1]).sum(),'beats average',(A[:,0]<A[:,2]).sum(),'sets',Counter(r[3] for r in rec),'cleaning',Counter(r[4] for r in rec))
s=np.array([r[5] for r in rec]); print(' spike in test:',s.sum(),A[s].mean(0).round(3),' not in test:',A[~s].mean(0).round(3))
