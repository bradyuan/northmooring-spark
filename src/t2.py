#!/usr/bin/env python3
"""SPARK PubMed/PMC T2: open-ended synthesis with citations, gated deterministically.
retrieve (LLM queries -> BM25 over PMC passages + PubMed abstracts) -> open LLM drafts sentences that quote
evidence -> gates in gate.py: every excerpt must exist in the cited passage, and each claim is checked against its own
excerpts by plain code and by a second model read. The excerpt gate is exact; the claim gates are filters with measured error rates.
usage: t2.py PUBMED_IDX PMC_IDX questions.jsonl out.jsonl [--gold sample.jsonl]"""
import argparse, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate
import tantivy
ap = argparse.ArgumentParser()
ap.add_argument("pidx"); ap.add_argument("cidx"); ap.add_argument("qs"); ap.add_argument("out")
ap.add_argument("--ollama", default="http://127.0.0.1:11434"); ap.add_argument("--model", default="qwen3:32b")
ap.add_argument("--team", default="northmooring"); ap.add_argument("--run", default="northmooring-t2-r1")
ap.add_argument("--k", type=int, default=14); ap.add_argument("--gold")
ap.add_argument("--support", choices=["off", "contradicted", "strict"], default="contradicted",
                help="second model read: drop CONTRADICTED claims only, or (strict) everything not SUPPORTED")
ap.add_argument("--llm-timeout", type=int, default=900, help="seconds per model call; raise it on a CPU")
ap.add_argument("--clip", type=int, default=3600, help="characters of each passage shown to the model; abstracts put the conclusion last")
ap.add_argument("--conflict", action="store_true", help="separate step that looks for two sources with opposing answers")
ap.add_argument("--trace", help="append every draft, claim and gate decision to this jsonl (for hand checking)")
a = ap.parse_args()
P = tantivy.Index.open(a.pidx); P.reload(); PS = P.searcher()
C = tantivy.Index.open(a.cidx); C.reload(); CS = C.searcher()
norm = lambda s: re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split()
safe = lambda s: " ".join(w for w in norm(s) if len(w) > 1)
ws = lambda s: re.sub(r"\s+", " ", s or "").strip()
def g(d, f): v = d.get_all(f) if hasattr(d, "get_all") else d[f]; return v[0] if v else ""
trace = open(a.trace, "a") if a.trace else None
def note(**k):
    if trace: trace.write(json.dumps(k, ensure_ascii=False) + "\n"); trace.flush()
def llm(prompt, fmt=True, seed=None, salvage=False):
    r = None
    body = {"model": a.model, "prompt": prompt + " /no_think", "stream": False, "options": {"temperature": 0, "num_ctx": 32768, "num_predict": 6000}}
    if fmt: body["format"] = "json"
    if seed is not None: body["options"].update(temperature=0.4, seed=seed)  # fixed seed: a retry stays reproducible
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(a.ollama + "/api/generate", json.dumps(body).encode(),
            {"Content-Type": "application/json"}), timeout=a.llm_timeout).read())
        if r.get("done_reason") == "length": print("llm reply hit the length cap", file=sys.stderr)
        r = re.sub(r"<think>.*?</think>", "", r["response"], flags=re.S)
        return json.loads(r)
    except Exception as e:
        print("llm err", e, file=sys.stderr)
        d = gate.salvage(r) if salvage else {}
        if d.get("sentences"): print("  salvaged", len(d["sentences"]), "complete sentences from a broken reply", flush=True); note(event="salvage", n=len(d["sentences"]))
        return d
obj = lambda d: d if isinstance(d, dict) else {}
def pubmeta(pmid):
    if not pmid: return None
    h = PS.search(P.parse_query(f'pmid:"{pmid}"', ["pmid"]), 1).hits
    return PS.doc(h[0][1]) if h else None
def retrieve(q):
    qs = [q] + [x for x in obj(llm("Write 3 short keyword search queries (synonyms, gene/drug names, mechanisms) for finding "
        'biomedical papers that answer this question. JSON {"queries":["..."]}. Question: ' + q)).get("queries") or [] if isinstance(x, str)][:3]
    pool = {}
    for i, qq in enumerate(qs):
        t = safe(qq)
        if not t: continue
        for sc, ad in CS.search(C.parse_query(t, ["text"]), 25).hits:
            d = CS.doc(ad); pid = g(d, "pid")
            key = ("pmc", pid); s = sc * (1.0 if i == 0 else 0.8)
            if s > pool.get(key, (0,))[0]: pool[key] = (s, {"id": pid, "pmcid": g(d, "pmcid"), "pmid": g(d, "pmid"), "text": g(d, "text")})
        for sc, ad in PS.search(P.parse_query(t, ["title", "abstract", "mesh"]), 15).hits:
            d = PS.doc(ad); pm = g(d, "pmid")
            if not g(d, "abstract"): continue
            key = ("pm", pm); s = sc * (1.0 if i == 0 else 0.8)
            if s > pool.get(key, (0,))[0]: pool[key] = (s, {"id": "PMID" + pm, "pmcid": g(d, "pmc"), "pmid": pm, "text": g(d, "title") + "\n\n" + g(d, "abstract")})
    out, per = [], {}
    for s, p in sorted(pool.values(), key=lambda x: -x[0]):
        doc = p["pmid"] or p["pmcid"]
        if per.get(doc, 0) >= 2: continue
        per[doc] = per.get(doc, 0) + 1; out.append(p)
        if len(out) >= a.k: break
    return out
def answer(q):
    ps = retrieve(q); best = None
    for seed in (None, 1, 2):  # an empty answer scores zero, so redraft before giving up
        kept, dropped = draft(q, ps, seed)
        if kept:
            c = conflict(q, ps) if a.conflict else None
            if c: kept.append(c)
            return build(kept, dropped)
        best = build(kept, dropped)
    s = fallback(q, ps)
    if s: print("  fallback: quoted sentence", flush=True); return build([(s[1], [(s[0], s[1])])], best[1])
    return best
def fallback(q, ps):
    """last resort: the retrieved sentence sharing the most words with the question, quoted and cited to itself."""
    w = {x for x in norm(q) if len(x) > 3}; c = [(len(w & set(norm(x))), -i, p, x) for i, p in enumerate(ps)
         for x in re.split(r"(?<=[.!?])\s+", ws(p["text"])) if 40 <= len(x) <= 400 and not x.endswith("?")]
    b = max(c, key=lambda t: t[:2], default=None)
    return (b[2], b[3]) if b and b[0] else None
def draft(q, ps, seed):
    ctx = "\n\n".join(f"[P{i+1}] {p['text'][:a.clip]}" for i, p in enumerate(ps))
    d = llm("You are writing an objective, concise biomedical evidence synthesis. Answer the question using ONLY the passages. "
            "No background filler. If passages disagree or evidence is mixed, say so in its own sentence. Every sentence must cite "
            "1-2 passages and copy a VERBATIM supporting excerpt (one full sentence) from each. "
            'Return JSON {"sentences":[{"text":"...","cites":[{"p":"P3","excerpt":"verbatim text"}]}]} with 3-8 sentences.\n\n'
            f"Question: {q}\n\nPassages:\n{ctx}", seed=seed, salvage=True)
    note(event="draft", q=q, seed=seed, passages=[p["id"] for p in ps], sentences=len(gate.clean_draft(d)))
    kept, dropped = [], 0
    for t, cites in gate.clean_draft(d):
        ev = []
        for n, quote in cites:
            if not 1 <= n <= len(ps): continue
            ex = gate.snap(quote, ps[n - 1]["text"])
            if ex: ev.append((ps[n - 1], ex))
        exs = [e for _, e in ev]
        why = "no citation survived" if not ev else "; ".join(gate.claim_conflicts(t, exs))
        v = None
        if not why and a.support != "off":
            v = gate.read_support(llm(gate.support_prompt(t, exs)))
            if v == "CONTRADICTED" or (a.support == "strict" and v != "SUPPORTED"): why = "model read: " + v
        note(event="claim", q=q, seed=seed, text=t, excerpts=exs, quotes=[c for _, c in cites], verdict=v, dropped=why)
        if why: dropped += 1; print("  drop:", why, "|", t[:100], flush=True); continue
        kept.append((t, ev))
    return kept, dropped
def conflict(q, ps):
    """-> (sentence, [(passage, excerpt), (passage, excerpt)]) when two DIFFERENT papers give opposing answers, else None.
    The model proposes the pair; plain code checks both quotes and the numbers; a second read sees only the two quotes."""
    ctx = "\n\n".join(f"[P{i+1}] {p['text'][:a.clip]}" for i, p in enumerate(ps))
    d = obj(llm("Read the passages and decide whether two of them report OPPOSING answers to the question: for example one trial found a "
        "benefit and another found no benefit or harm. A difference in dose, size of effect or topic alone is not an opposing "
        "answer. Ignore passages about other questions. Most questions have no conflict.\n"
        'If there is none return JSON {"conflict":false}. If there is one return JSON {"conflict":true,"a":{"p":"P1","excerpt":"verbatim '
        'conclusion sentence"},"b":{"p":"P2","excerpt":"verbatim conclusion sentence"},"sentence":"one sentence that states both findings '
        'and that the evidence is conflicting"}\n\n' + f"Question: {q}\n\nPassages:\n{ctx}"))
    c, why = gate.clean_conflict(d, ps); v = None
    if c:
        v = gate.read_opposed(llm(gate.opposed_prompt(q, [e for _, e in c[1]])))
        if v != "OPPOSED": why = "second read: " + v
    note(event="conflict", q=q, raw=d, pair=[p["id"] for p, _ in c[1]] if c else [], sentence=c[0] if c else None, dropped=why)
    print("  conflict:", why or "stated", flush=True)
    return None if why else c
def build(kept, dropped):
    refs, sents, kept_ex = {}, [], 0
    for t, ev in kept:
        ok = []
        for p, ex in ev:
            doc = p["pmid"] or p["pmcid"]
            if doc not in refs: refs[doc] = {"n": str(len(refs) + 1), "p": p, "ex": []}
            if ex not in refs[doc]["ex"]: refs[doc]["ex"].append(ex)
            if refs[doc]["n"] not in ok: ok.append(refs[doc]["n"])
            kept_ex += 1
        sents.append((t, ok))
    used = {n for _, ok in sents for n in ok}
    refs = {k: v for k, v in refs.items() if v["n"] in used}
    lines, rl, rj = [], [], []
    for r in sorted(refs.values(), key=lambda r: int(r["n"])):
        p = r["p"]; m = pubmeta(p["pmid"]); rid = ", ".join(x for x in (p["pmid"] and "PMID: " + p["pmid"], p["pmcid"] and "PMCID: " + p["pmcid"]) if x)
        if m:
            au = [x.strip() for x in g(m, "authors").split(";") if x.strip()]
            cit = f'{", ".join(au[:3])}{", et al" if len(au) > 3 else ""}. {g(m, "title")} {g(m, "journal")}. {g(m, "year")[:4]}. {rid}.'
        else: cit = rid + "."
        rl.append(f'[{r["n"]}] {cit}')
        rj.append({"reference_id": r["n"], "citation": rid, "record_id": rid, "ref_excerpt": " ... ".join(r["ex"])})
    body = " ".join(f'{t} [{"][".join(ok)}]' if not t.endswith(".") else f'{t[:-1]} [{"][".join(ok)}].' for t, ok in sents)
    return {"response_str": body + "\nReferences\n" + "\n".join(rl),
            "sentences": [{f"sentence{i+1}": {"text": t, "supported_citations": ok}} for i, (t, ok) in enumerate(sents)],
            "references": rj}, dropped, kept_ex
gold = {}
if a.gold:
    for l in open(a.gold):
        r = json.loads(l); gold[r["metadata"]["info_need_id"]] = set(re.findall(r"PMID:\s*(\d+)", json.dumps(r["references"])))
rows = []
for l in open(a.qs):
    r = json.loads(l); m = r.get("metadata", r)
    rows.append((m.get("info_need_id") or r.get("id"), m.get("info_need") or r.get("q")))
done = set()
if os.path.exists(a.out):  # resume: keep finished questions, drop a half-written last line
    keep = []
    for l in open(a.out):
        try: r = json.loads(l)
        except ValueError: continue
        if r["metadata"].get("submission_id") != a.run: sys.exit(f"{a.out} holds another run ({r['metadata'].get('submission_id')}); move it away first")
        done.add(r["metadata"]["info_need_id"]); keep.append(l)
    open(a.out, "w").writelines(keep)
out = open(a.out, "a"); tot = {"s": 0, "drop": 0, "hit": 0, "gold": 0}
for qid, q in rows:
    if qid in done: continue
    res, dropped, kx = answer(q)
    rec = {"metadata": {"team_id": a.team, "submission_id": a.run, "info_need_id": qid, "info_need": q}, **res}
    out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush()
    got = set(re.findall(r"PMID:\s*(\d+)", json.dumps(res["references"])))
    tot["s"] += len(res["sentences"]); tot["drop"] += dropped
    if qid in gold: tot["hit"] += len(got & gold[qid]); tot["gold"] += len(gold[qid])
    print(qid, "sent", len(res["sentences"]), "dropped", dropped, "refs", len(res["references"]), "gold-hit", len(got & gold.get(qid, set())), flush=True)
print("SUMMARY", json.dumps(tot), "gold-ref recall %.2f" % (tot["hit"] / tot["gold"]) if tot["gold"] else "")
