"""desk.py px TICKER...            price now, moves over 1/5/20 sessions against the index, daily swing, dollars traded a day, last 12 days
   desk.py since TICKER YYYY-MM-DD move from the close before that day until now, against the index
   desk.py filings TICKER [days]   the company's own SEC filings with links
   desk.py doc URL [start] [chars] text of an SEC page or exhibit (an index page lists its documents)
   desk.py items REGEX [days] [src-regex]   what the bot collected, newest first (git fetch origin desk-raw first)
   desk.py leads REGEX             what its filter thought of it
   desk.py latest FORM [pages]     the SEC's newest filings of a form right now (8-K, 424B5, S-1, SC 13D, NT 10-K ...), 100 a page
   desk.py cash TICKER             quarters of cash, from the SEC's numbers"""
import sys, os, re, json, time, fcntl, hashlib, html, datetime as dt
B=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,B+"/../../src"); K=os.environ.get("DESK_CACHE","/tmp/desk_cache"); os.makedirs(K,exist_ok=True)
os.environ.setdefault("NOTES_DIR",K)
import httpx
def cached(url,age,get):
    f=K+"/"+hashlib.md5(url.encode()).hexdigest()
    if os.path.exists(f) and time.time()-os.path.getmtime(f)<age: return open(f,encoding="utf8").read()
    t=get(); open(f+f".{os.getpid()}","w",encoding="utf8").write(t); os.replace(f+f".{os.getpid()}",f); return t
def sec(url):
    def get():
        with open(K+"/sec.lock","w") as l:
            fcntl.flock(l,fcntl.LOCK_EX); time.sleep(.35)
            r=httpx.get(url,headers={"User-Agent":"tradebot research","Accept-Encoding":"gzip"},timeout=40,follow_redirects=True)
        r.raise_for_status(); return r.text
    return cached(url,900,get)
def chart(t):
    def get():
        for i in range(4):
            r=httpx.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}",params={"range":"6mo","interval":"1d","includePrePost":"true"},headers={"User-Agent":"Mozilla/5.0"},timeout=20)
            if r.status_code in(200,404): return r.text
            time.sleep(2+3*i)
        raise SystemExit(f"Yahoo refuses ({r.status_code}); try again in a minute")
    j=json.loads(cached("px"+t,300,get))["chart"]
    if not j.get("result"): raise SystemExit(f"{t}: Yahoo does not know it")
    r=j["result"][0]; q=r["indicators"]["quote"][0]; off=r["meta"].get("gmtoffset",0)
    rows=[(dt.datetime.fromtimestamp(a+off,dt.UTC).date().isoformat(),o,h,l,c,v or 0) for a,o,h,l,c,v in zip(r.get("timestamp",[]),q["open"],q["high"],q["low"],q["close"],q["volume"]) if c]
    return r["meta"],rows
IX={"AX":"^AXJO","L":"^FTSE","KS":"^KS11","KQ":"^KS11","TW":"^TWII","T":"^N225","HK":"^HSI","DE":"^GDAXI","TO":"^GSPTSE"}
ix=lambda t: IX.get(t.rsplit(".",1)[1],"SPY") if "." in t else "SPY"
def px(t):
    m,R=chart(t); _,I=chart(ix(t)); idx={r[0]:r[4] for r in I}; c=[r[4] for r in R]
    def mv(n):
        if len(R)<=n: return "-"
        a,b=R[-1-n],R[-1]; k=[idx.get(x[0]) for x in(a,b)]; return f"{(b[4]/a[4]-1)*100:+.1f}%"+(f" (index {(k[1]/k[0]-1)*100:+.1f}%)" if all(k) else "")
    sw=sorted(abs(c[i]/c[i-1]-1) for i in range(max(1,len(c)-60),len(c))); adv=sum(r[4]*r[5] for r in R[-20:])/max(1,len(R[-20:]))
    print(f"{t} {m.get('longName') or m.get('shortName')} [{m.get('instrumentType')}, {m.get('currency')}] last {m.get('regularMarketPrice')} at {dt.datetime.fromtimestamp(m.get('regularMarketTime',0),dt.UTC):%d %b %H:%M} UTC; 1d {mv(1)}, 5d {mv(5)}, 20d {mv(20)}; typical day {sum(sw)/max(1,len(sw))*100:.1f}%; trades {adv/1e6:.1f}M {m.get('currency')} a day; 52w {m.get('fiftyTwoWeekLow')}-{m.get('fiftyTwoWeekHigh')}")
    print("   "+" | ".join(f"{r[0][5:]} {r[4]:.4g} ({r[5]/1e6:.2f}M)" for r in R[-12:]))
def since(t,d):
    m,R=chart(t); _,I=chart(ix(t)); a=[r for r in R if r[0]<d][-1]; i=[r for r in I if r[0]<d][-1]; b=[r for r in I if r[0]<=R[-1][0]][-1]
    print(f"{t} from {a[4]:.4g} ({a[0]}) to {R[-1][4]:.4g} ({R[-1][0]}): {(R[-1][4]/a[4]-1)*100:+.1f}%, index {(b[4]/i[4]-1)*100:+.1f}%")
def cik(t):
    d=json.loads(cached("ciks",86400,lambda: sec("https://www.sec.gov/files/company_tickers.json")))
    for x in d.values():
        if x["ticker"]==t.upper().replace(".","-"): return x["cik_str"]
    raise SystemExit(f"{t}: not in the SEC's list")
def filings(t,days=60):
    n=cik(t); r=json.loads(sec(f"https://data.sec.gov/submissions/CIK{n:010d}.json")); f=r["filings"]["recent"]; cut=(dt.date.today()-dt.timedelta(days=int(days))).isoformat(); print(r["name"],"|",r.get("sicDescription"))
    for i,d in enumerate(f["filingDate"]):
        if d<cut: break
        print(d,f["acceptanceDateTime"][i][11:16]+"Z",f["form"][i],f["items"][i] if "items" in f else "",f"https://www.sec.gov/Archives/edgar/data/{n}/{f['accessionNumber'][i].replace('-','')}/{f['primaryDocument'][i]}")
def doc(u,a=0,n=9000):
    h=sec(u); 
    if u.endswith("-index.htm") or u.endswith("/"): print("\n".join(sorted(set(re.findall(r'href="(/Archives/[^"]+)"',h))))); return
    t=re.sub(r"(?is)<(script|style|ix:header).*?</\1>"," ",h); t=re.sub(r"(?i)</(p|div|tr|h\d|li)>|<br[^>]*>","\n",t); t=html.unescape(re.sub(r"<[^>]+>"," ",t)); t=re.sub(r"[ \t\xa0]+"," ",t); t=re.sub(r"\n\s*\n+","\n",t)
    a,n=int(a),int(n); print(f"[{len(t)} characters, showing {a} to {min(len(t),a+n)}]\n"+t[a:a+n])
def latest(form,pages=1):
    for p in range(int(pages)):
        x=sec(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form.replace(' ','+')}&owner=exclude&count=100&start={p*100}&output=atom")
        for e in re.findall(r"<entry>(.*?)</entry>",x,re.S):
            g=lambda a: html.unescape(re.sub(r"<[^>]+>"," ",html.unescape((re.search(a,e,re.S) or [0,""])[1]))).strip()
            if "Reporting" in g(r"<title>(.*?)</title>"): continue
            print(g(r"<updated>(.*?)</updated>")[5:16],g(r"<title>(.*?)</title>")[:90],"|",re.sub(r"\s+"," ",re.sub(r".*?Size: \S+ \S+","",g(r"<summary[^>]*>(.*?)</summary>"),flags=re.S))[:200],"|",(re.search(r'href="([^"]+)"',e) or [0,""])[1])
def load(k,days=10):
    import subprocess,gzip
    g=lambda *a: subprocess.run(["git","-C",B,*a],capture_output=True).stdout
    names=[n for n in g("ls-tree","-r","--name-only","--full-tree","origin/desk-raw").decode().split() if n.startswith(f"raw/{k}/")][-days:]
    return [json.loads(l) for n in names for l in gzip.decompress(g("show","origin/desk-raw:"+n)).decode().splitlines() if l.strip()]
def items(rx,days=4,src="."):
    r=re.compile(rx,re.I); s=re.compile(src,re.I); cut=(dt.datetime.now(dt.UTC).replace(tzinfo=None)-dt.timedelta(days=float(days))).isoformat(); n=0
    for x in reversed(load("items")):
        tx=re.sub(r"<[^>]+>"," ",x.get("x") or ""); 
        if x["seen"]>=cut.replace("T"," ") and s.search(x["src"]) and (r.search(x["title"]) or r.search(tx[:3000])):
            print(f"#{x['id']} {x['src']} {x['pub'][5:16]} {x['title'][:200]} | {x['url'][:160]}"); 
            if not x["src"].startswith("news"): print("     "+re.sub(r"\s+"," ",tx)[:400])
            n+=1
            if n>=40: print("... more; narrow the search"); break
    print(n,"found")
def leads(rx):
    r=re.compile(rx,re.I)
    for x in reversed(load("leads")):
        if r.search(json.dumps(x)): print(f"{x['created'][5:16]} prio {x['prio']} {x['status']} {','.join(x['tickers'])} | {x['theme'][:260]} | {x['why'][:260]}")
def cash(t):
    from tradebot import cash as c
    print(c._ask(t))
if __name__=="__main__":
    a=sys.argv[1:]
    if not a: print(__doc__); sys.exit()
    if a[0]=="px":
        for t in a[1:]:
            try: px(t)
            except SystemExit as e: print(e)
    else: {"since":since,"filings":filings,"doc":doc,"items":items,"leads":leads,"cash":cash,"latest":latest}[a[0]](*a[1:])
