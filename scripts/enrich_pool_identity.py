import json,time
from pathlib import Path
from urllib.request import urlopen,Request
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
source=Path("data/nhl-pool-universe.json")
out=Path("data/nhl-pool-identities.json")
players=json.loads(source.read_text())["players"]
cache=json.loads(out.read_text()).get("players",{}) if out.exists() else {}
def fetch(p):
    pid=str(p["nhl_id"])
    for attempt in range(3):
        try:
            with urlopen(Request(f"https://api-web.nhle.com/v1/player/{pid}/landing",headers={"User-Agent":"Hockeynetic/1.0"}),timeout=15) as r:
                d=json.load(r)
            if str(d.get("playerId"))!=pid or not d.get("birthDate"): raise ValueError("Unverified identity")
            return pid,{"nhl_id":int(pid),"name":" ".join(d.get(k,{}).get("default","") for k in ("firstName","lastName")),"birth_date":d["birthDate"],"country":d.get("birthCountry"),"position":d.get("position"),"shoots":d.get("shootsCatches"),"height_in":d.get("heightInInches"),"weight_lb":d.get("weightInPounds"),"team":d.get("currentTeamAbbrev"),"draft":d.get("draftDetails"),"photo":d.get("headshot"),"career_seasons":[r for r in d.get("seasonTotals",[]) if r.get("leagueAbbrev")=="NHL" and r.get("gameTypeId")==2],"career_totals":d.get("careerTotals",{}).get("regularSeason",{}),"checked_at":datetime.now(timezone.utc).isoformat()}
        except Exception as e:
            if attempt==2: print(pid,str(e),flush=True)
            else: time.sleep(2**attempt)
    return pid,None
pending=[p for p in players if "career_seasons" not in cache.get(str(p["nhl_id"]),{}) or not cache.get(str(p["nhl_id"]),{}).get("birth_date") or cache.get(str(p["nhl_id"]),{}).get("checked_at","")[:10]!=datetime.now(timezone.utc).date().isoformat()]
for start in range(0,len(pending),100):
    with ThreadPoolExecutor(max_workers=4) as pool:
        for pid,row in pool.map(fetch,pending[start:start+100]):
            if row: cache[pid]=row
    tmp=out.with_suffix(".tmp")
    tmp.write_text(json.dumps({"players":cache},ensure_ascii=False,separators=(",",":"))+"\n")
    tmp.replace(out)
    print("Verified",len(cache),"of",len(players),flush=True)
print("Remaining",sum(not cache.get(str(p["nhl_id"]),{}).get("birth_date") for p in players))

# Audit every player against independent official career totals.
audit={"players":len(players),"verified":0,"player_seasons":0,"issues":[]}
for p in players:
    pid=str(p["nhl_id"])
    row=cache.get(pid,{})
    seasons=row.get("career_seasons")
    totals=row.get("career_totals",{})
    if not isinstance(seasons,list) or not isinstance(totals.get("gamesPlayed"),int):
        audit["issues"].append({"id":pid,"reason":"Missing career data"})
        continue
    audit["player_seasons"]+=len({r["season"] for r in seasons})
    diffs={}
    for k in ("gamesPlayed","goals","assists","points","wins"):
        if not isinstance(totals.get(k),int): continue
        values=[r.get(k) for r in seasons]
        actual=sum(values) if all(isinstance(v,int) for v in values) else None
        if actual!=totals[k]: diffs[k]={"sum":actual,"official":totals[k]}
    if diffs: audit["issues"].append({"id":pid,"name":row.get("name"),"differences":diffs})
    else: audit["verified"]+=1
Path("data/nhl-career-audit.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2))
print("CAREER AUDIT",json.dumps(audit,ensure_ascii=False),flush=True)
