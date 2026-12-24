"""Has the desk looked at this already? seen.py TICKER... ; without a ticker: everything"""
import sys,json,glob,gzip,subprocess
R=W=sys.path[0]+"/../.."
want={t.upper() for t in sys.argv[1:]}
out=[]
for f in sorted(glob.glob(W+"/inbox/*.json")):
    d=json.load(open(f))
    for r in (d.get("rejected") or [d]):
        if r.get("ticker"): out.append((f.split("/")[-1][:13],r["ticker"],r.get("direction",""),"rejected" if "rejected" in f else "idea/close",(r.get("reason") or r.get("summary") or "")[:160]))
names=subprocess.run(["git","-C",R,"ls-tree","-r","--name-only","--full-tree","origin/desk-raw"],capture_output=True,text=True).stdout.split()
for n in names:
    if n.startswith("raw/leads/"):
        for l in gzip.decompress(subprocess.run(["git","-C",R,"show","origin/desk-raw:"+n],capture_output=True).stdout).decode().splitlines():
            r=json.loads(l); [out.append((n[10:20],t,r.get("urg",""),r.get("status",""),(r.get("theme") or "")[:200]+" // "+(r.get("why") or "")[:120])) for t in r.get("tickers") or [""]]
for o in out:
    if not want or o[1].upper() in want: print(*o,sep=" | ")
