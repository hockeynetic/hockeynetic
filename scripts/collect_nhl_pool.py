"""Collect regular-season NHL skaters and goalies, deduplicated by official ID."""
import json, time
from urllib.error import HTTPError
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from datetime import datetime, timezone

def get(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent":"Hockeynetic/1.0"}), timeout=40) as r:
                return json.load(r)
        except HTTPError as e:
            print("NHL HTTP",e.code,e.read().decode(errors="replace")[:1500],flush=True)
            if attempt == 2: raise
            time.sleep(2 ** attempt)
        except Exception:
            if attempt == 2: raise
            time.sleep(2 ** attempt)

now = datetime.now(timezone.utc)
year = now.year if now.month >= 9 else now.year - 1
print("Collecting seasons ending with",year,flush=True)
seasons = [int(f"{y}{y+1}") for y in range(year-2,year+1)]
players = {}
coverage = []
teams="ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split()
for season in seasons:
    seen=set()
    for team in teams:
        data=get(f"https://api-web.nhle.com/v1/club-stats/{team}/{season}/2")
        for kind in ("skaters","goalies"):
            for row in data[kind]:
                if int(row.get("gamesPlayed",0))<1: continue
                pid=int(row["playerId"])
                seen.add(pid)
                name=" ".join(row.get(k,{}).get("default","") for k in ("firstName","lastName"))
                p=players.setdefault(pid,{"nhl_id":pid,"name":name,"position":row.get("positionCode") or ("G" if kind=="goalies" else None),"seasons":{}})
                p["seasons"].setdefault(str(season),{})[team]=row
        print(season,team,len(seen),flush=True)
        time.sleep(.15)
    if len(seen)<500: raise RuntimeError(f"Incomplete season {season}: {len(seen)}")
    coverage.append({"season":season,"teams":len(teams),"players":len(seen)})
out = Path("data/nhl-pool-universe.json")
out.parent.mkdir(exist_ok=True)
tmp = out.with_suffix(".tmp")
tmp.write_text(json.dumps({"source":"NHL Stats REST API","seasons":seasons,"coverage":coverage,"players":sorted(players.values(),key=lambda p:p["nhl_id"])},ensure_ascii=False,separators=(",",":"))+"\n")
tmp.replace(out)
print(json.dumps({"unique_players":len(players),"coverage":coverage}))
