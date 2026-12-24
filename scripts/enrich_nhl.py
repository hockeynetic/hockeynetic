import json, time, unicodedata, re
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from datetime import datetime, timezone
src=Path("data/hockeynetic-janvier-2027.json")
out=Path("data/nhl-profiles.json")
players=json.loads(src.read_text())["players"]
cache=json.loads(out.read_text()).get("players",{}) if out.exists() else {}
def norm(s):
    return re.sub(r"[^a-z0-9]","",unicodedata.normalize("NFKD",s or "").encode("ascii","ignore").decode().lower())
def get(url):
    time.sleep(.35)
    with urlopen(Request(url,headers={"User-Agent":"Hockeynetic data refresh/1.0"}),timeout=20) as r:
        return json.load(r)
def save():
    tmp=out.with_suffix(".tmp")
    tmp.write_text(json.dumps({"source":"NHL public web endpoints","players":cache},ensure_ascii=False,indent=2)+"\n")
    tmp.replace(out)
now=datetime.now(timezone.utc)
processed=0
for p in sorted(players, key=lambda p: cache.get(str(p['source_order']),{}).get('checked_at','')):
    key=str(p["source_order"])
    old=cache.get(key,{})
    if old.get("name")!=p["name"] or old.get("source_birth_date")!=p.get("birth_date"):
        old={}
    if old.get("checked_at","")[:10]==now.date().isoformat(): continue
    if processed>=100: break
    processed+=1
    try:
        ids=[old["nhl_id"]] if old.get("nhl_id") else []
        if not ids:
            hits=get("https://search.d3.nhle.com/api/v1/search/player?"+urlencode({"culture":"en-us","limit":20,"q":p["name"]}))
            ids=list(dict.fromkeys(h["playerId"] for h in hits if norm(h.get("name"))==norm(p["name"])))
        matches=[]
        for i in ids:
            d=get(f"https://api-web.nhle.com/v1/player/{i}/landing")
            name=d.get("firstName",{}).get("default","")+" "+d.get("lastName",{}).get("default","")
            if norm(name)!=norm(p["name"]): continue
            if not p.get("birth_date") or d.get("birthDate")!=p["birth_date"]: continue
            matches.append(d)
        base={"name":p["name"],"source_birth_date":p.get("birth_date"),"checked_at":now.isoformat()}
        if len(matches)==1:
            d=matches[0]
            cache[key]={**base,"status":"matched","nhl_id":d["playerId"],"birth_date":d.get("birthDate"),"birth_country":d.get("birthCountry"),"nhl_team":d.get("currentTeamAbbrev"),"position":d.get("position"),"height_in":d.get("heightInInches"),"weight_lb":d.get("weightInPounds"),"headshot_url":d.get("headshot"),"featured_stats":d.get("featuredStats"),"season_totals":d.get("seasonTotals")}
        else:
            cache[key]={**base,"status":"review" if ids else "not_found","candidate_ids":ids}
        save()
    except Exception as e:
        print(p["name"],type(e).__name__,str(e)[:200])
        if not old: cache[key]={"name":p["name"],"source_birth_date":p.get("birth_date"),"status":"retry","checked_at":now.isoformat()}
        save()
print("Processed",processed,"matched",sum(v.get("status")=="matched" for v in cache.values()))
