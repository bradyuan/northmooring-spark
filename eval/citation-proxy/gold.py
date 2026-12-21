"""gold = the primary paper: same normalized title, not a letter/comment/news/reply, has authors; earliest PMID if several. Never uses citations."""
import json,os,re,run
H=os.path.dirname(os.path.abspath(__file__)); out={}
R=[json.loads(l) for l in open(H+"/runs.jsonl")]
D=run.fetch(sorted({g for r in R for g in r["gold"]}))
for r in R:
    ok=[g for g in r["gold"] if g in D and D[g]["author"] and not re.search("letter|comment|news|erratum|editorial",D[g]["types"].lower())]
    out[r["q"]]=[min(ok,key=int)] if ok else []
json.dump(out,open(H+"/gold.json","w"),indent=1); print(sum(map(bool,out.values())),"of",len(out)); [print("NO GOLD",q[:90]) for q,g in out.items() if not g]
