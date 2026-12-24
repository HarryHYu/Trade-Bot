"""premovers.py [min %] : every US stock at $1+ trading $3M+ a day whose price outside the session differs from the last close (Yahoo spark)"""
import sys,httpx,time,datetime as dt
from concurrent.futures import ThreadPoolExecutor
B=sys.path[0]; lim=float(sys.argv[1]) if len(sys.argv)>1 else 4
A={t:float(a) for t,a in (l.split() for l in open(B+"/universe.txt"))}; u=list(A)      # US stocks at $1+ trading $3M+ a day, December 2026
c=httpx.Client(headers={"User-Agent":"Mozilla/5.0"},timeout=25)
def ask(k):
    for i in range(3):
        try:
            r=c.get("https://query1.finance.yahoo.com/v7/finance/spark",params={"symbols":",".join(k),"range":"1d","interval":"5m","includePrePost":"true"})
            if r.status_code==200: return r.json()["spark"]["result"] or []
        except Exception: pass
        time.sleep(2+2*i)
    return []
now=time.time(); out=[]; n=0
with ThreadPoolExecutor(4) as ex:
    for res in ex.map(ask,[u[i:i+20] for i in range(0,len(u),20)]):
        for x in res:
            m=x["response"][0]["meta"]; n+=1; r=x["response"][0]; ts=r.get("timestamp") or []; q=r["indicators"]["quote"][0]; cl=m.get("regularMarketPrice"); t0=m.get("regularMarketTime",0)
            fp=m.get("fulldayPrice"); ft=m.get("fulldayTime") or 0
            if not fp or not cl: continue
            out.append(((fp/cl-1)*100,x["symbol"],cl,fp,dt.datetime.fromtimestamp(ft,dt.UTC).strftime("%d %H:%M") if ft else "?",A.get(x["symbol"],0),m.get("regularMarketChangePercent") or 0,(m.get("shortName") or "")[:28],m.get("fulldayVolume")))
print(f"{len(u)} stocks asked, {n} answered, {len(out)} with a price outside the session")
for m,s,cl,p,t,a,d,nm,k in sorted(out,key=lambda o:-abs(o[0])):
    if abs(m)>=lim: print(f"{m:+6.1f}% {s:6} {cl:.4g} -> {p:.4g} at {t} vol {k}, last day {d:+.1f}%, {a:.0f}M/day {nm}")
