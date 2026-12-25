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
def special(gid,season):
    import re
    from html.parser import HTMLParser
    class Cells(HTMLParser):
        def __init__(self):
            super().__init__(); self.cells=[]
        def handle_data(self,d):
            if d.strip(): self.cells.append(d.strip())
    box=get(f"gamecenter/{gid}/boxscore")
    url=f"https://www.nhl.com/scores/htmlreports/{season}/ES{gid[-6:]}.HTM"
    with urlopen(Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=30) as r:
        p=Cells();p.feed(r.read().decode("latin-1"))
    cells=p.cells
    sec=lambda t:sum(int(v)*60**i for i,v in enumerate(reversed(t.split(":"))))
    result={}
    # Team summary lists visitors first, then home. Match sweater, position and total TOI.
    cursor=cells.index("TEAM SUMMARY")
    for side in ("awayTeam","homeTeam"):
        cursor=cells.index("EV",cursor)+1
        roster=box["playerByGameStats"][side]
        for player in sorted(roster["forwards"]+roster["defense"],key=lambda x:x["sweaterNumber"]):
            number=str(player["sweaterNumber"])
            matches=[]
            for i in range(cursor,len(cells)-8):
                if cells[i]==number and cells[i+1]==player["position"] and "," in cells[i+2]:
                    for j in range(i+3,min(i+16,len(cells)-5)):
                        if cells[j]==player["toi"] and cells[j+1].isdigit() and all(re.fullmatch(r"\d{1,2}:\d{2}",v) for v in cells[j+2:j+6]):
                            if abs(sec(cells[j])-sum(sec(v) for v in cells[j+3:j+6]))<=2:
                                matches.append((i,sec(cells[j+3]),sec(cells[j+4])))
                    if matches: break
            if len(matches)!=1: raise ValueError(f"Unmatched TOI {gid} {side} {number} {player['toi']}")
            i,pp,pk=matches[0];cursor=i+3
            result[str(player["playerId"])]=dict(ppSeconds=pp,pkSeconds=pk)
    return gid,result
def save(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,separators=(",",":")))
    tmp.replace(path)
def main():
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
        specialpath=Path(f"data/pool-special-{season}.json")
        specialcache=json.loads(specialpath.read_text()) if specialpath.exists() else {}
        missing_special=sorted(ids-set(specialcache))[:1500]
        def collect(gid):
            try: return special(gid,season)
            except Exception as e:
                print("SPECIAL ERROR",gid,str(e),flush=True);return gid,None
        with ThreadPoolExecutor(max_workers=4) as pool:
            for gid,row in pool.map(collect,missing_special):
                if row is not None and set(row)==set(cache[gid]): specialcache[gid]=row
        save(specialpath,specialcache)
        print("SPECIAL COVERAGE",season,len(ids & set(specialcache)),len(ids),flush=True)
        totals=defaultdict(lambda:defaultdict(int))
        for gid in ids:
            for pid,row in cache[gid].items():
                totals[pid]["gamesPlayed"]+=1
                for k,v in row.items(): totals[pid][k]+=v
                if ids.issubset(specialcache):
                    for k,v in specialcache[gid][pid].items(): totals[pid][k]+=v
        save(Path(f"data/pool-extras-{season}.json"),{"games":len(ids),"players":totals})
if __name__=="__main__": main()
