"""Checks the two output files of the container test. usage: check.py DATA_DIR"""
import json, pathlib, sys
D = pathlib.Path(sys.argv[1]); L = lambda n: [json.loads(l) for l in open(D / n)]
q1, o1, q2, o2 = L("q1.jsonl"), L("o1.jsonl"), L("q2.jsonl"), L("o2.jsonl")
ok = len(o1) == len(q1) and all(1 <= len(r["response"]) <= 5 and all(x.startswith("PMID: ") for x in r["response"]) for r in o1)
ok2 = len(o2) == len(q2) and all(r["sentences"] and r["references"] for r in o2)
print("t1 records", len(o1), "schema", ok, "· gold returned", sum(q["gold"][0] in " ".join(r["response"]) for q, r in zip(q1, o1)), "of", len(q1))
print("t2 records", len(o2), "non-empty", ok2, "· sentences", [len(r["sentences"]) for r in o2])
sys.exit(not (ok and ok2))
