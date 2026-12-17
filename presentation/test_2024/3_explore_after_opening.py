from common import *
w=book('Data_to_Complete_hackathon.xlsx')['Hist Cs_']
col={w.cell(2,k).value.strftime('%Y-%m'):k for k in range(3,w.max_column+1) if isinstance(w.cell(2,k).value,date)}
g=lambda j,m:[w.cell(r,col[m]).value for r in(j,j+8)]
C={j:{m:(lambda p,a:a/p if num(p) and p>0 and num(a) else None)(*g(j,m)) for m in DEV+TEST} for j in range(3,11)}
allv=[v for c in C.values() for m,v in c.items() if m in DEV and v]; print('dev client range',min(allv),max(allv),'mean dev client ratios')
for m in DEV[-2:]+TEST: print(m,*(f'{C[j][m]:.3f}' if C[j][m] else '  -  ' for j in C))
P={r['month']:r for r in csv.DictReader(open(HERE/'results.csv'))}
def med(m): return st.median(C[j][m] for j in C if C[j][m])
def tot(m):
    q=[g(j,m) for j in C]; q=[(p,a) for p,a in q if num(p) and p>0 and num(a)]; return sum(a for p,a in q)/sum(p for p,a in q)
for j in C:
    for m in TEST:
        v=C[j][m]
        if v and not min(allv)<=v<=max(allv):
            p,a=g(j,m); ap=st.median(g(j,x)[0] for x in DEV[-12:] if num(g(j,x)[0])); print('outside dev range',j-2,m,round(v,4),'production vs 2023 median',round(p/ap,3))
print('dev monthly range',min(st.fmean(C[j][m] for j in C if C[j][m]) for m in DEV),max(st.fmean(C[j][m] for j in C if C[j][m]) for m in DEV))
def sc(t,real,ms):
    print(t,len(ms),{k:f"{100*st.fmean(abs(float(P[m][k])-real(m)) for m in ms)/st.fmean(real(m) for m in ms):.3f}%" for k in('Ridge_B','Ridge_A','PCR_G9','OCP','past_mean','recent_cs')},'RidgeB wins vs past mean',sum(abs(float(P[m]['Ridge_B'])-real(m))<abs(float(P[m]['past_mean'])-real(m)) for m in ms))
real=lambda m:float(P[m]['real'])
sc('all',real,TEST); sc('no Feb',real,[m for m in TEST if m!='2024-02']); sc('Jun-Nov',real,TEST[5:]); sc('Jan-May',real,TEST[:5])
sc('client median',med,TEST); sc('total acid/total production',tot,TEST)
lo,hi=min(allv),max(allv); trim=lambda m:st.fmean(v for v in(C[j][m] for j in C) if v and lo<=v<=hi); sc('clients within 2021-23 range',trim,TEST)
print({m:(round(med(m),4),round(tot(m),4),round(trim(m),4)) for m in TEST})
print('corr rank RidgeB-real', [round(float(P[m]['Ridge_B'])-real(m),4) for m in TEST])
