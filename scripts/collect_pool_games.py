import json,time
from pathlib import Path
from urllib.request import urlopen,Request
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
BASE="https://api-web.nhle.com/v1/"
def get(path):
    for attempt in range(3):
        try:
            with urlopen(Request(BASE+path,headers={"User-Agent":"Hockeynetic/1.0"}),timeout=30) as r:
                return json.load(r)
        except Exception:
            if attempt==2: raise
            time.sleep(2**attempt)
def game(gid):
    box=get(f"gamecenter/{gid}/boxscore")
    pbp=get(f"gamecenter/{gid}/play-by-play")
    if box.get("gameState") not in ("OFF","FINAL"): raise ValueError("Not final")
    rows={}
    for side in ("homeTeam","awayTeam"):
        for group in ("forwards","defense"):
            for p in box["playerByGameStats"][side][group]:
                rows[str(p["playerId"])]={k:p[k] for k in ("hits","blockedShots","takeaways")}
                rows[str(p["playerId"])].update(faceoffs=0,faceoffWins=0)
    for play in pbp["plays"]:
        if play.get("typeDescKey")=="faceoff":
            d=play["details"]
            for key in ("winningPlayerId","losingPlayerId"):
                pid=str(d[key])
                if pid not in rows: raise ValueError("Unmatched faceoff "+pid)
                rows[pid]["faceoffs"]+=1
                if key=="winningPlayerId": rows[pid]["faceoffWins"]+=1
    return str(gid),rows
def save(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,separators=(",",":")))
    tmp.replace(path)
def main():
    # Inspect official game report schemas before choosing special-teams source.
    gid="2024020001"
    for endpoint in ("boxscore","landing","play-by-play"):
        d=get(f"gamecenter/{gid}/{endpoint}")
        print("PROBE",endpoint,list(d),flush=True)
        if endpoint=="boxscore":
            print("PROBE skater",d["playerByGameStats"]["homeTeam"]["forwards"][0],flush=True)
        if endpoint=="landing":
            print("PROBE summary",list(d.get("summary",{})),flush=True)
    d=get("player/8478402/game-log/20242025/2")
    print("PROBE game log",d.get("gameLog",[{}])[0],flush=True)
    universe=json.loads(Path("data/nhl-pool-universe.json").read_text())
    teams="ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split()
    for season in reversed(universe["seasons"]):
        ids=set()
        for team in teams:
            for g in get(f"club-schedule-season/{team}/{season}")["games"]:
                if g["gameType"]==2 and g["gameState"] in ("OFF","FINAL"): ids.add(str(g["id"]))
        path=Path(f"data/pool-games-{season}.json")
        cache=json.loads(path.read_text()) if path.exists() else {}
        missing=sorted(ids-set(cache))[:1500]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for gid,rows in pool.map(game,missing): cache[gid]=rows
        save(path,cache)
        print(season,"coverage",len(ids & set(cache)),len(ids),flush=True)
        if not ids or not ids.issubset(cache): continue
        totals=defaultdict(lambda:defaultdict(int))
        for gid in ids:
            for pid,row in cache[gid].items():
                totals[pid]["gamesPlayed"]+=1
                for k,v in row.items(): totals[pid][k]+=v
        save(Path(f"data/pool-extras-{season}.json"),{"games":len(ids),"players":totals})
if __name__=="__main__": main()
