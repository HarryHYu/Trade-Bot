"""pre.py TICKER... : trades outside the session since the last close (Yahoo, minute bars)"""
import sys,httpx,datetime as dt
from concurrent.futures import ThreadPoolExecutor
def one(t):
    r=httpx.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}",params={"range":"2d","interval":"5m","includePrePost":"true"},headers={"User-Agent":"Mozilla/5.0"},timeout=20).json()["chart"]["result"][0]
    m=r["meta"]; q=r["indicators"]["quote"][0]; close=m["regularMarketPrice"]; t0=m["regularMarketTime"]
    b=[(a,c,v or 0) for a,c,v in zip(r["timestamp"],q["close"],q["volume"]) if c and a>=t0]
    return f"{t:9} close {close:g} "+" | ".join(f"{dt.datetime.fromtimestamp(a,dt.UTC):%d %H:%M} {c:.4g} ({(c/close-1)*100:+.1f}%)" for a,c,v in (b[:2]+b[-4:] if len(b)>6 else b))
for x in ThreadPoolExecutor(6).map(lambda t:(lambda: one(t))() if 1 else 0, sys.argv[1:]): print(x)
