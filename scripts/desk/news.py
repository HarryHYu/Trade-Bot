"""news.py "query" ... : newest Google News headlines of the last 2 days for each query"""
import sys,httpx,re,html,email.utils as eu,datetime as dt
from concurrent.futures import ThreadPoolExecutor
def one(q):
    r=httpx.get("https://news.google.com/rss/search",params={"q":q+" when:2d","hl":"en-US","gl":"US","ceid":"US:en"},headers={"User-Agent":"tradebot research"},timeout=20,follow_redirects=True).text
    o=[]
    for i in re.findall(r"<item>(.*?)</item>",r,re.S):
        t=html.unescape(re.search(r"<title>(.*?)</title>",i,re.S)[1]); d=eu.parsedate_to_datetime(re.search(r"<pubDate>(.*?)</pubDate>",i)[1]).astimezone(dt.UTC)
        o.append((d,t))
    return q,sorted(o,reverse=True)[:9]
for q,o in ThreadPoolExecutor(5).map(one,sys.argv[1:]):
    print("##",q); [print("  ",f"{d:%d %H:%M}",t[:170]) for d,t in o]
