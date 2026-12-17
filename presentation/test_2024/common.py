"""One-time 2024 test: shared loading rules (same rules as the project's strict date policy)."""
import csv, json, math, re, hashlib, statistics as st
from collections import Counter
from datetime import date, datetime
from pathlib import Path
import openpyxl
from openpyxl.utils.datetime import from_excel
HERE=Path(__file__).resolve().parent; R=HERE.parents[1]; DL=Path.home()/'Downloads'
HASH={'Data_to_Complete_hackathon.xlsx':'d1e71dff1cd2d7f08d8a8dbaad420081e65b13bf64bddd3f95e6b0a00fcd0c98','dataset_02.xlsx':'32cfce3dac31fc7189ddc95fc314067625a7987c9be16bfd929712521393f8a9'}
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
num=lambda v:type(v) in(int,float) and math.isfinite(v)
TEST=[f'2024-{m:02}' for m in range(1,12)]
DEV=[f'{y}-{m:02}' for y in(2021,2022,2023) for m in range(1,13)]
def book(n):
    assert sha(DL/n)==HASH[n]; return openpyxl.load_workbook(DL/n,read_only=n.startswith('dataset'),data_only=True)
def month(v):
    if isinstance(v,date): return v.isoformat()[:7]
    if num(v):
        if v<1 or 60<=v<61: return ''
        try: return from_excel(v).isoformat()[:7]
        except (OverflowError,ValueError): return ''
    t=str(v or '').strip()
    if not re.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}',t): return ''
    try: d=datetime.strptime(t,'%d/%m/%Y')
    except ValueError: return ''
    return '' if d.day<=12 and d.day!=d.month else d.isoformat()[:7]
