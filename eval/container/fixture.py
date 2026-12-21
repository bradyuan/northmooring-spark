"""Small real fixture for the container test. IN: one parsed snapshot file (jsonl.gz). OUT dir gets pmc/ and question files.
PMC full text is NOT used: abstracts of records that have a PMCID stand in for it. Tests packaging, not answer quality.
usage: fixture.py PARSED.jsonl.gz OUT"""
import gzip, json, pathlib, sys
O = pathlib.Path(sys.argv[2]); (O / "pmc").mkdir(parents=True, exist_ok=True)
R = [json.loads(l) for l in gzip.open(sys.argv[1], "rt")]
full = [r for r in R if len(r["abstract"]) > 600 and r["title"] and r["authors"]]
pmc = [r for r in full if r["pmc"]] or full[:500]
with gzip.open(O / "pmc/pmc-000.jsonl.gz", "wt") as f:
    for r in pmc: f.write(json.dumps({"pmcid": r["pmc"] or "PMC" + r["pmid"], "pmid": r["pmid"], "paras": [r["abstract"]]}) + "\n")
pick = [full[i * len(full) // 4 + 7] for i in range(3)]
(O / "q1.jsonl").write_text("".join(json.dumps({"metadata": {"info_need_id": f"S1_{i}", "info_need": f"Which paper is titled '{r['title']}'?"}, "gold": [r["pmid"]]}) + "\n" for i, r in enumerate(pick)))
(O / "q2.jsonl").write_text("".join(json.dumps({"metadata": {"info_need_id": f"S2_{i}", "info_need": f"What does the evidence show about: {r['title'].rstrip('.')}?"}}) + "\n" for i, r in enumerate(pick[:2])))
print("records", len(R), "pmc stand-ins", len(pmc), "gold", [r["pmid"] for r in pick])
