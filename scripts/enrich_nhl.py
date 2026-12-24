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
aliases={"Anton Silayev":["Anton Silaev"],"Benjamin Kindel":["Ben Kindel"],"Gabriel Perreault":["Gabe Perreault"],"Yegor Surin":["Egor Surin"],"Michael Brandsegg-Nygård":["Michael Brandsegg-Nygard"]}
aliases["Matthew Savoie"]=["Matt Savoie"]
aliases["Adam Novotný"]=["Adam Novotny"]
aliases["Tij Iginla"]=[]
aliases.update({"L.J. Mooney":["LJ Mooney"],"William Zellers":["Will Zellers"],"Haoxi Wang":["Simon Wang"],"Cameron Lund":["Cam Lund"],"Oscar Fisker Mølgaard":["Oscar Fisker Molgaard"],"Felix Unger Sorum":["Felix Unger Sörum"],"Lenni Hameenaho":["Lenni Hämeenaho"],"Dmitri Buchelnikov":["Dmitry Buchelnikov"]})
birth_overrides={("Tij Iginla","2006-08-01"):"2006-08-04"} # Verified by Hockey Canada, IIHF and NHLPA
verified_ids={("Beckett Hamilton","2008-03-28"):8486044,("Tinus Luc Koblar","2007-07-21"):8485564,("Matthew Savoie","2004-01-01"):8483512,("Michael Brandsegg-Nygård","2005-10-05"):8484794,("Tij Iginla","2006-08-04"):8484795}
processed=0
identity_version=2
def needs_recheck(p, old):
    return old.get("status")=="review" and not p.get("birth_date") and old.get("identity_version",0)<identity_version
for p in sorted(players, key=lambda p: (0 if (p['name'] in aliases or (p['name'],p.get('birth_date')) in verified_ids) and cache.get(str(p['source_order']),{}).get('status')!='matched' else 1 if needs_recheck(p,cache.get(str(p['source_order']),{})) else 2, cache.get(str(p['source_order']),{}).get('checked_at',''))):
    key=str(p["source_order"])
    old=cache.get(key,{})
    if old.get("name")!=p["name"] or old.get("source_birth_date")!=p.get("birth_date"):
        old={}
    if old.get("checked_at","")[:10]==now.date().isoformat() and not needs_recheck(p,old) and not (old.get("status")!="matched" and not old.get("alias_checked") and ((p["name"],p.get("birth_date")) in verified_ids or p["name"] in aliases)): continue
    if processed>=100: break
    processed+=1
    try:
        verified=verified_ids.get((p["name"],p.get("birth_date")))
        ids=[verified] if verified else ([old["nhl_id"]] if old.get("nhl_id") else [])
        if not ids:
            hits=[]
            names=[p["name"]]+aliases.get(p["name"],[])
            for query in names:
                hits.extend(get("https://search.d3.nhle.com/api/v1/search/player?"+urlencode({"culture":"en-us","limit":20,"q":query})))
            ids=list(dict.fromkeys(h["playerId"] for h in hits if norm(h.get("name")) in {norm(n) for n in names}))
        matches=[]
        candidates=[]
        for i in ids:
            d=get(f"https://api-web.nhle.com/v1/player/{i}/landing")
            name=d.get("firstName",{}).get("default","")+" "+d.get("lastName",{}).get("default","")
            if norm(name) not in {norm(n) for n in [p["name"]]+aliases.get(p["name"],[])}: continue
            expected_birth=birth_overrides.get((p["name"],p.get("birth_date")),p.get("birth_date"))
            candidates.append({"nhl_id":d.get("playerId"),"name":name,"birth_date":d.get("birthDate"),"draft_details":d.get("draftDetails"),"position":d.get("position")})
            if expected_birth:
                if d.get("birthDate")!=expected_birth: continue
            else:
                positions=re.split(r"[,/\s]+",str(p.get("position") or "").replace("LW","L").replace("RW","R"))
                if not d.get("birthDate") or norm(name)!=norm(p["name"]) or not p.get("team") or (d.get("draftDetails") or {}).get("teamAbbrev")!=p["team"] or d.get("position") not in positions: continue
            matches.append(d)
        base={"identity_version":identity_version,"name":p["name"],"source_birth_date":p.get("birth_date"),"checked_at":now.isoformat(),"alias_checked":p["name"] in aliases or verified is not None}
        if len(matches)==1:
            d=matches[0]
            cache[key]={**base,"status":"matched","identity_method":"name_birth_date" if p.get("birth_date") else "name_draft_team_position","nhl_id":d["playerId"],"birth_date":d.get("birthDate"),"birth_country":d.get("birthCountry"),"nhl_team":d.get("currentTeamAbbrev"),"position":d.get("position"),"shoots_catches":d.get("shootsCatches"),"draft_details":d.get("draftDetails"),"current_team_id":d.get("currentTeamId"),"height_in":d.get("heightInInches"),"weight_lb":d.get("weightInPounds"),"headshot_url":d.get("headshot"),"featured_stats":d.get("featuredStats"),"season_totals":d.get("seasonTotals")}
        else:
            cache[key]={**base,"status":"review" if ids else "not_found","candidate_ids":ids,"candidate_details":candidates}
        save()
    except Exception as e:
        print(p["name"],type(e).__name__,str(e)[:200])
        if not old: cache[key]={"name":p["name"],"source_birth_date":p.get("birth_date"),"status":"retry","checked_at":now.isoformat()}
        save()
print("Processed",processed,"matched",sum(v.get("status")=="matched" for v in cache.values()))
