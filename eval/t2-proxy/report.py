#!/usr/bin/env python3
"""usage: report.py RESULTS_DIR (one folder per question: out.jsonl, trace.jsonl, valid.txt) -> table + claims.tsv for hand reading"""
import collections, csv, json, pathlib, re, sys
D = pathlib.Path(sys.argv[1]); H = pathlib.Path(__file__).parent; Q = [json.loads(l) for l in open(H / "questions.jsonl")]
J = lambda p: [json.loads(l) for l in open(p)] if p.exists() else []
why, ver, claims, ok3, fb, val, n = collections.Counter(), collections.Counter(), [], 0, 0, 0, 0
for q in Q:
    d = next(iter(D.glob(f"*{q['id']}")), D / q["id"]); out, tr = J(d / "out.jsonl"), J(d / "trace.jsonl")
    if not out: print(q["id"], "NO OUTPUT"); continue
    n += 1; c = [t for t in tr if t["event"] == "claim"]; dr = [t for t in tr if t["event"] == "draft"]; last = dr[-1]["seed"] if dr else None
    kept = [t for t in c if not t["dropped"] and t["seed"] == last]; ns = len(out[0]["sentences"]); f = not kept
    v = "1/1 records valid" in (d / "valid.txt").read_text() if (d / "valid.txt").exists() else False
    fb += f; val += v; ok3 += ns >= 3 and not f
    for t in c: why[re.sub(r":? .*", "", t["dropped"]) if t["dropped"] else "kept"] += 1
    for t in kept: ver[t["verdict"]] += 1; claims.append([q["id"], t["verdict"], t["text"], " || ".join(t["excerpts"])])
    got = set(re.findall(r"PMID:\s*(\d+)", json.dumps(out[0]["references"])))
    print(q["id"], "drafts", len(dr), "written", len(c), "in answer", ns, "FALLBACK" if f else "", "salvaged", sum(t["event"] == "salvage" for t in tr),
          "valid", v, "sample refs cited", len(got & set(q["sample_refs"])), "of", len(q["sample_refs"]))
print(f"\noutputs {n} of {len(Q)} · line 1 valid {val} · line 2 fallbacks {fb} · line 3 three or more sentences {ok3} · line 4 hand-read claims.tsv ({len(claims)} sentences)")
print("all sentences written, by fate:", dict(why)); print("kept sentences, second model read:", dict(ver), "(strict would keep SUPPORTED only)")
csv.writer(open(D / "claims.tsv", "w"), delimiter="\t").writerows([["question", "model_read", "claim", "excerpts"]] + claims)
