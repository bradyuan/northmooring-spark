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
print(n, "malformed replies handled;", "FAILED" if bad else "all pass"); sys.exit(bool(bad))
