"""page.py URL [chars] : plain text of a web page"""
import sys,httpx,re,html
r=httpx.get(sys.argv[1],headers={"User-Agent":"Mozilla/5.0 (compatible; tradebot research)"},timeout=25,follow_redirects=True)
t=re.sub(r"(?is)<(script|style|noscript|svg|nav|footer).*?</\1>"," ",r.text); t=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",t)))
print(r.status_code,len(t)); print(t[int(sys.argv[3]) if len(sys.argv)>3 else 0:][:int(sys.argv[2]) if len(sys.argv)>2 else 6000])
