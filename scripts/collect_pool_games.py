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
    # Probe official event summary and time-on-ice report.
    for report in ("ES","TH","TV"):
        url=f"https://www.nhl.com/scores/htmlreports/20242025/{report}020001.HTM"
        try:
            with urlopen(Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=30) as r:
                html=r.read().decode("latin-1")
            from html.parser import HTMLParser
            class Cells(HTMLParser):
                def __init__(self):
                    super().__init__(); self.cells=[]
                def handle_data(self,d):
                    if d.strip(): self.cells.append(d.strip())
            p=Cells();p.feed(html)
            print("REPORT",report,len(html),p.cells[:230],flush=True)
        except Exception as e: print("REPORT ERROR",report,str(e),flush=True)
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
