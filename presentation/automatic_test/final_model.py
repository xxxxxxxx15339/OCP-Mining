"""Fit the base-case equation: the automatic procedure's final choice, on all 47 months."""
import io,contextlib
src=open(__file__.replace('final_model.py','run.py')).read().split('# 2. 200 random')[0]
with contextlib.redirect_stdout(io.StringIO()): exec(src)
s_,lam,cl=fin; f=SETS[s_]; tr=np.arange(N); X,y=data(tr,cl); A=X[:,[C.index(c) for c in f]]
med=np.nanmedian(A,0); B=np.where(np.isnan(A),med,A); mu=B.mean(0); sd=B.std(0); Z=(B-mu)/sd
G=8*Z.T@Z; beta=np.linalg.solve(G+lam*np.eye(len(f)),8*Z.T@(y-y.mean())); b=beta/sd; b0=y.mean()-mu@b
grad=-2*8*Z.T@(y-y.mean()-Z@beta)+2*lam*beta
p=b0+B@b; assert abs(p-fits(X,y,tr,tr)[s_,lam]).max()<1e-12 and abs(grad).max()<1e-9
d2=np.linalg.svd(Z,compute_uv=False)**2; shr=8*d2/(8*d2+lam)
out=dict(name='Auto-Ridge',set=s_,fields=f,penalty=lam,cleaning=bool(cl),intercept=b0,slopes=dict(zip(f,b.tolist())),beta=dict(zip(f,beta.tolist())),mean=dict(zip(f,mu.tolist())),sd=dict(zip(f,sd.tolist())),median=dict(zip(f,med.tolist())),min=dict(zip(f,B.min(0).tolist())),max=dict(zip(f,B.max(0).tolist())),ybar=y.mean(),missing=dict(zip(f,np.isnan(A).sum(0).tolist())),shrink=shr.tolist(),edf=float(shr.sum()),share=(d2/d2.sum()).tolist(),corr_P_Ca=float(np.corrcoef(B[:,0],B[:,1])[0,1]),
 dropped_lab=int(sum((lambda v,t:(abs(v-np.median(t))>10*1.4826*np.median(abs(t-np.median(t)))).sum())(np.concatenate([V[i][C.index(c)] for i in tr]),np.concatenate([V[i][C.index(c)] for i in tr])) for c in f)),dropped_clients=int(((Pd<.3*np.nanmedian(Pd,0))).sum()),runner_up=[[CAND[k],float(L[6:].mean(0)[k])] for k in np.argsort(L[6:].mean(0))[:6]])
(HERE/'final_model.json').write_text(json.dumps(out,indent=1)); print(json.dumps(out,indent=0))
