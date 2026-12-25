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
for season in seasons:
    for kind in ("skater","goalie"):
        print("Collecting",season,kind,flush=True)
        start = 0
        seen = set()
        while True:
            params = {"isAggregate":"true","isGame":"false","start":start,"limit":100,
                      "sort":json.dumps([{"property":"points" if kind=="skater" else "wins","direction":"DESC"}],separators=(",",":")),
                      "factCayenneExp":"gamesPlayed>=1",
                      "cayenneExp":f"gameTypeId=2 and seasonId<={season} and seasonId>={season}"}
            result = get("https://api.nhle.com/stats/rest/en/"+kind+"/summary?"+urlencode(params))
            rows = result["data"]
            for row in rows:
                pid = int(row["playerId"])
                if int(row["gamesPlayed"]) < 1: continue
                seen.add(pid)
                p = players.setdefault(pid,{"nhl_id":pid,"name":row.get("skaterFullName") or row.get("goalieFullName"),"position":row.get("positionCode") or ("G" if kind=="goalie" else None),"seasons":{}})
                p["seasons"][str(season)] = row
            start += len(rows)
            if start >= int(result["total"]): break
            if not rows: raise RuntimeError("Incomplete pagination")
            time.sleep(.25)
        if len(seen)<int(result["total"]): raise RuntimeError("Incomplete unique player coverage")
        if not seen: raise RuntimeError(f"No results for {season} {kind}")
        coverage.append({"season":season,"kind":kind,"players":len(seen)})
out = Path("data/nhl-pool-universe.json")
out.parent.mkdir(exist_ok=True)
tmp = out.with_suffix(".tmp")
tmp.write_text(json.dumps({"source":"NHL Stats REST API","seasons":seasons,"coverage":coverage,"players":sorted(players.values(),key=lambda p:p["nhl_id"])},ensure_ascii=False,separators=(",",":"))+"\n")
tmp.replace(out)
print(json.dumps({"unique_players":len(players),"coverage":coverage}))
