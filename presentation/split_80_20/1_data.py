from common import *
ALL=DEV+TEST; TRAIN=ALL[:38]
leg={r['source_column']:r['original_header'] for r in csv.DictReader(open(R/'day6-run/legend.csv'))}
it=iter(book('dataset_02.xlsx')['Sheet_02'].values); head=next(it); ix={c:head.index(leg[c]) for c in 'ODSFLEQR'}
rows=list(it); cnt=Counter(rows); by={m:[] for m in ALL}
for r in rows:
    m=month(r[0])
    if cnt[r]==1 and m in by: by[m].append(r)
val={c:{m:[r[ix[c]] for r in by[m] if num(r[ix[c]])] for m in ALL} for c in ix}
print('Jan 2024 SO4',sorted(val['S']['2024-01']))
for c in ix:
    t=[v for m in TRAIN for v in val[c][m]]; md=st.median(t); mad=1.4826*st.median(abs(v-md) for v in t)
    far=[(m,v) for m in ALL for v in val[c][m] if abs(v-md)>10*mad]
    print(c,'train median',round(md,3),'robust sd',round(mad,3),'n',len(t),'beyond 10 robust sd:',far[:15],len(far))
w=book('Data_to_Complete_hackathon.xlsx')['Hist Cs_']
col={w.cell(2,k).value.strftime('%Y-%m'):k for k in range(3,w.max_column+1) if isinstance(w.cell(2,k).value,date)}
low=[]
for j in range(3,11):
    p={m:w.cell(j,col[m]).value for m in ALL}; md=st.median(v for m,v in p.items() if m in TRAIN and num(v) and v>0)
    for m,v in p.items():
        if num(v) and 0<v<.3*md: low.append((m,j-2,round(v/md,3),round(w.cell(j+8,col[m]).value/v,4)))
print('production below 30% of client median (month, client, share, Cs):',sorted(low))
