"""Run: python3 test_gate.py DIR_WITH_gate.py (no index, no model)."""
import itertools, json, random, sys
sys.path.insert(0, sys.argv[1]); import gate
T = "BTK mutations were found in 12 of 20 patients. Ibrutinib reduced relapse compared with placebo in this trial."
bad = 0
def ck(name, got, want):
    global bad
    if got != want: bad += 1; print("FAIL", name, got, want)
ck("verbatim", gate.snap("BTK mutations were found in 12 of 20 patients.", T), "BTK mutations were found in 12 of 20 patients.")
ck("near-quote snaps to source", gate.snap("BTK mutations were found in 15 of 20 patients.", T), "BTK mutations were found in 12 of 20 patients.")
ck("invented quote", gate.snap("Venetoclax cured every patient in the study.", T), None)
ck("number clash", bool(gate.claim_conflicts("Mutations were found in 15 patients.", [T])), True)
ck("number ok", gate.claim_conflicts("Mutations were found in 12 patients.", [T]), [])
ck("name digits ignored", gate.claim_conflicts("CD8 and IL-6 mattered in COVID-19.", ["Text without them."]), [])
ck("direction clash", bool(gate.claim_conflicts("Ibrutinib increased relapse.", ["Ibrutinib reduced relapse compared with placebo."])), True)
junk = [None, 1, "x", [], {}, [1], {"p": "P1"}, {"p": None, "excerpt": 5}, {"text": 3}, {"text": "a", "cites": "P1"}, {"text": "a", "cites": [None, "P1", {"p": "P1", "excerpt": None}]}]
n = 0
for j in junk + [{"sentences": x} for x in junk] + [{"sentences": list(p)} for p in itertools.permutations(junk, 2)]:
    try: gate.clean_draft(j); gate.read_support(j); n += 1
    except Exception as e: bad += 1; print("CRASH", repr(j)[:80], repr(e))
ck("good draft", gate.clean_draft({"sentences": [{"text": "X [P1].", "cites": [{"p": "P1", "excerpt": "q"}]}]}), [("X .", [(1, "q")])])
# salvage: a reply cut off anywhere keeps its complete sentences, never raises
S = lambda i: {"text": f"Claim {i} {{odd}} \"q\".", "cites": [{"p": f"P{i}", "excerpt": "verbatim } text"}]}
full = json.dumps({"sentences": [S(1), S(2), S(3)]}); N = lambda r: len(gate.salvage(r)["sentences"])
cut = [N(full[:k]) for k in range(len(full) + 1)]
ck("salvage: every cut point", (cut == sorted(cut), cut[0], cut[-1]), (True, 0, 3))
ck("salvage: missing comma", N(full.replace('}, {"text": "Claim 2', '} {"text": "Claim 2')), 3)
ck("salvage: broken middle one", N(full.replace('"text": "Claim 2', '"text" "Claim 2')), 2)
ck("salvage: nothing there", [N(x) for x in ("", None, '{"sentences":', "{{{")], [0, 0, 0, 0])
P2 = [{"pmid": "1", "pmcid": "", "text": T}, {"pmid": "2", "pmcid": "", "text": "Ibrutinib did not reduce relapse in the second trial of 90 patients."}]
def cf(**k): return {"conflict": True, "a": {"p": "P1", "excerpt": "Ibrutinib reduced relapse compared with placebo in this trial."}, "b": {"p": "P2", "excerpt": P2[1]["text"]}, "sentence": "One trial found less relapse and another did not.", **k}
ck("conflict ok", gate.clean_conflict(cf(), P2)[1], "")
ck("conflict none", gate.clean_conflict({"conflict": False}, P2)[1], "none reported")
ck("conflict same paper", gate.clean_conflict(cf(b=cf()["a"]), P2)[1], "same paper")
ck("conflict invented quote", gate.clean_conflict(cf(b={"p": "P2", "excerpt": "Venetoclax cured every patient in the study."}), P2)[1], "quote not found")
ck("conflict invented number", gate.clean_conflict(cf(sentence="A trial of 77 patients disagreed with the other one."), P2)[1], "number not in evidence")
ck("conflict no passage", gate.clean_conflict(cf(b={"p": "P9", "excerpt": "x"}), P2)[1], "no such passage")
for j in junk + [cf(a=x) for x in junk] + [cf(sentence=x) for x in junk]:
    try: gate.clean_conflict(j, P2); gate.read_opposed(j); n += 1
    except Exception as e: bad += 1; print("CRASH", repr(j)[:80], repr(e))
print(n, "malformed replies handled;", "FAILED" if bad else "all pass"); sys.exit(bool(bad))
