import json
from pathlib import Path
from collections import Counter
source=json.loads(Path("data/hockeynetic-janvier-2027.json").read_text())["players"]
profiles=json.loads(Path("data/nhl-profiles.json").read_text())["players"]
counts=Counter()
leagues=Counter()
review=[]
for p in source:
    d=profiles.get(str(p["source_order"]),{})
    if d.get("name")!=p["name"] or d.get("source_birth_date")!=p.get("birth_date"):
        d={}
    status=d.get("status","pending")
    counts[status]+=1
    if status!="matched":
        if status!="pending": review.append({"name":p["name"],"status":status,"candidate_ids":d.get("candidate_ids",[]),"candidate_details":d.get("candidate_details",[]),"source_birth_date":p.get("birth_date"),"source_draft":p.get("draft"),"source_team":p.get("team")})
        continue
    rows=d.get("season_totals") or []
    leagues.update({r["leagueAbbrev"] for r in rows if r.get("leagueAbbrev")})
    current=[r for r in rows if str(r.get("season"))=="20262027" and r.get("gameTypeId")==2]
    missing=[]
    if not current: missing.append("current_regular_season_stats")
    if not d.get("headshot_url"): missing.append("portrait")
    if not d.get("shoots_catches"): missing.append("handedness")
    if missing: review.append({"name":p["name"],"nhl_id":d.get("nhl_id"),"missing":missing})
report={"total":len(source),"identity_status":dict(counts),"historical_leagues":dict(leagues.most_common()),"review":review}
Path("data/coverage-audit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
print(json.dumps(report["identity_status"]))
