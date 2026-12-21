"""Claim-gate test on SciFact (expert-labelled biomedical claims, Wadden et al. 2020).
usage: scifact.py DATA_DIR train|dev OUT [--llm qwen3:8b] [--limit N]
SUPPORT/CONTRADICT pairs use the experts' rationale sentences; NOT_ENOUGH pairs use the two sentences of the cited
abstract that share the most words with the claim (the abstract was judged to hold no evidence)."""
import argparse, collections, json, pathlib, random, re, sys, urllib.request
ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("split"); ap.add_argument("out")
ap.add_argument("--llm"); ap.add_argument("--limit", type=int); ap.add_argument("--gate", required=True); a = ap.parse_args()
sys.path.insert(0, a.gate); import gate
D = pathlib.Path(a.data); co = {str(r["doc_id"]): r for r in map(json.loads, open(D / "corpus.jsonl"))}
tok = lambda s: set(re.findall(r"[a-z0-9]{3,}", s.lower())); rows = []
for r in map(json.loads, open(D / f"claims_{a.split}.jsonl")):
    for d, evs in r["evidence"].items():
        idx = sorted({i for e in evs for i in e["sentences"]})
        rows.append((r["id"], d, evs[0]["label"], r["claim"], [co[d]["abstract"][i].strip() for i in idx]))
    if not r["evidence"]:
        d = str(r["cited_doc_ids"][0]); ab = co[d]["abstract"]
        top = sorted(range(len(ab)), key=lambda i: -len(tok(ab[i]) & tok(r["claim"])))[:2]
        rows.append((r["id"], d, "NOT_ENOUGH", r["claim"], [ab[i].strip() for i in sorted(top)]))
random.Random(7).shuffle(rows); rows = rows[:a.limit]
def llm(p):
    b = {"model": a.llm, "prompt": p + " /no_think", "stream": False, "format": "json", "think": False, "options": {"temperature": 0, "num_ctx": 8192}}
    r = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=300)
    try: return json.loads(json.loads(r.read())["response"])
    except ValueError: return {}
f = open(a.out, "w"); T = collections.defaultdict(collections.Counter)
for i, d, lab, c, ex in rows:
    code = gate.claim_conflicts(c, ex); v = gate.read_support(llm(gate.support_prompt(c, ex))) if a.llm else None
    f.write(json.dumps({"id": i, "doc": d, "label": lab, "claim": c, "code": code, "llm": v}) + "\n"); f.flush()
    T[lab]["n"] += 1; T[lab]["code_drop"] += bool(code)
    if v: T[lab]["llm_" + v] += 1; T[lab]["llm_drop"] += v != "SUPPORTED"; T[lab]["either_drop"] += bool(code) or v != "SUPPORTED"
    for why in code: T[lab][why.split(":")[0]] += 1
for l in T: print(l, dict(T[l]))
