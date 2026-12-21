#!/usr/bin/env python3
"""usage: score.py RESULTS_DIR -> step hits, false alarms, named papers cited per arm, and read.tsv for hand reading.
RESULTS_DIR holds any folders with <id>.<arm>.jsonl and <id>.<arm>.trace.jsonl; arm = old (1,800 characters, no step) or new."""
import collections, csv, json, pathlib, re, sys
D = pathlib.Path(sys.argv[1]); Q = [json.loads(l) for l in open(pathlib.Path(__file__).parent / "questions.jsonl")]
J = lambda n: [json.loads(l) for p in D.rglob(n) for l in open(p)]
W = re.compile(r"conflict|mixed|inconsisten|contradict|contrast|whereas|however|disagree|while |controver|differ", re.I)
c, rows = collections.Counter(), []
for q in Q:
    for arm in ("old", "new"):
        o, t = J(f"{q['id']}.{arm}.jsonl"), J(f"{q['id']}.{arm}.trace.jsonl"); L = q["label"]
        if not o: print(q["id"], arm, "NO OUTPUT"); c["missing"] += 1; continue
        cited = set(re.findall(r"PMID:\s*(\d+)", json.dumps(o[0]["references"]))); c[arm, L, "n"] += 1
        c[arm, L, "both named papers cited"] += set(q["pmids"]) <= cited
        st = [x for x in t if x["event"] == "conflict"]; said = [x for x in st if not x["dropped"]]
        for x in said:
            hit = {"PMID" + p for p in q["pmids"]} == set(x["pair"]); c["step", L, "stated"] += 1; c["step", L, "named pair"] += hit
            rows.append([q["id"], arm, "STEP", hit, x["sentence"]])
        if arm == "new": print(q["id"], "step:", "stated " + str(said[0]["pair"]) if said else (st[-1]["dropped"] if st else "not reached (fallback answer)"))
        step = {x["sentence"] for x in said}
        for s in o[0]["sentences"]:
            x = next(iter(s.values()))["text"]
            if x not in step and W.search(x): rows.append([q["id"], arm, "DRAFT", "", x])
for k, v in sorted(c.items(), key=str): print(k, v)
print(f"line 1: named pair stated on {c['step','C','named pair']} of 12 conflict questions (needs 8) · line 2: a conflict stated on {c['step','S','stated']} of 12 agreeing questions (at most 1)")
csv.writer(open(D / "read.tsv", "w"), delimiter="\t").writerows([["question", "arm", "source", "named pair", "sentence"]] + rows)
