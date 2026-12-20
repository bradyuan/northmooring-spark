#!/usr/bin/env python3
"""SPARK PubMed/PMC T2: open-ended synthesis with citations, gated deterministically.
retrieve (LLM queries -> BM25 over PMC passages + PubMed abstracts) -> open LLM drafts sentences that quote
evidence -> GROUNDING GATE: every excerpt must be a verbatim substring of the cited passage (else it is snapped
to the source sentence it paraphrases when similarity >= 0.75, else dropped); a sentence with no surviving
citation is dropped. Nothing ungrounded is ever emitted.
usage: t2.py PUBMED_IDX PMC_IDX questions.jsonl out.jsonl [--gold sample.jsonl]"""
import argparse, json, re, sys, urllib.request, difflib
import tantivy
ap = argparse.ArgumentParser()
ap.add_argument("pidx"); ap.add_argument("cidx"); ap.add_argument("qs"); ap.add_argument("out")
ap.add_argument("--ollama", default="http://127.0.0.1:11434"); ap.add_argument("--model", default="qwen3:32b")
ap.add_argument("--team", default="northmooring"); ap.add_argument("--run", default="northmooring-t2-r1")
ap.add_argument("--k", type=int, default=14); ap.add_argument("--gold")
a = ap.parse_args()
P = tantivy.Index.open(a.pidx); P.reload(); PS = P.searcher()
C = tantivy.Index.open(a.cidx); C.reload(); CS = C.searcher()
norm = lambda s: re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split()
safe = lambda s: " ".join(w for w in norm(s) if len(w) > 1)
ws = lambda s: re.sub(r"\s+", " ", s or "").strip()
def g(d, f): v = d.get_all(f) if hasattr(d, "get_all") else d[f]; return v[0] if v else ""
def llm(prompt, fmt=True):
    body = {"model": a.model, "prompt": prompt + " /no_think", "stream": False, "options": {"temperature": 0, "num_ctx": 32768}}
    if fmt: body["format"] = "json"
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(a.ollama + "/api/generate", json.dumps(body).encode(),
            {"Content-Type": "application/json"}), timeout=900).read())["response"]
        return json.loads(re.sub(r"<think>.*?</think>", "", r, flags=re.S))
    except Exception as e:
        print("llm err", e, file=sys.stderr); return {}
def pubmeta(pmid):
    if not pmid: return None
    h = PS.search(P.parse_query(f'pmid:"{pmid}"', ["pmid"]), 1).hits
    return PS.doc(h[0][1]) if h else None
def retrieve(q):
    qs = [q] + [x for x in llm("Write 3 short keyword search queries (synonyms, gene/drug names, mechanisms) for finding "
        'biomedical papers that answer this question. JSON {"queries":["..."]}. Question: ' + q).get("queries", [])][:3]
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
def snap(ex, text):
    """verbatim -> keep; else the source sentence it paraphrases (>=0.75) -> that sentence; else None."""
    e, t = ws(ex), ws(text)
    if len(e) >= 20 and e in t: return e
    best = (0, None)
    for s in re.split(r"(?<=[.!?])\s+", t):
        r = difflib.SequenceMatcher(None, e.lower(), s.lower()).ratio()
        if r > best[0]: best = (r, s)
    return best[1] if best[0] >= 0.75 and len(best[1]) >= 20 else None
def answer(q):
    ps = retrieve(q)
    ctx = "\n\n".join(f"[P{i+1}] {p['text'][:1800]}" for i, p in enumerate(ps))
    d = llm("You are writing an objective, concise biomedical evidence synthesis. Answer the question using ONLY the passages. "
            "No background filler. If passages disagree or evidence is mixed, say so in its own sentence. Every sentence must cite "
            "1-2 passages and copy a VERBATIM supporting excerpt (one full sentence) from each. "
            'Return JSON {"sentences":[{"text":"...","cites":[{"p":"P3","excerpt":"verbatim text"}]}]} with 3-8 sentences.\n\n'
            f"Question: {q}\n\nPassages:\n{ctx}")
    refs, sents, dropped, kept_ex = {}, [], 0, 0
    for s in d.get("sentences", []):
        ok = []
        for c in s.get("cites", []):
            m = re.match(r"P(\d+)$", str(c.get("p", "")).strip())
            if not m or not (1 <= int(m.group(1)) <= len(ps)): continue
            p = ps[int(m.group(1)) - 1]; ex = snap(c.get("excerpt", ""), p["text"])
            if not ex: continue
            doc = p["pmid"] or p["pmcid"]
            if doc not in refs: refs[doc] = {"n": str(len(refs) + 1), "p": p, "ex": []}
            if ex not in refs[doc]["ex"]: refs[doc]["ex"].append(ex)
            if refs[doc]["n"] not in ok: ok.append(refs[doc]["n"])
            kept_ex += 1
        t = ws(re.sub(r"\[\s*P?\d+(\s*,\s*P?\d+)*\s*\]", "", s.get("text", "")))
        if ok and t: sents.append((t, ok))
        else: dropped += 1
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
out = open(a.out, "w"); tot = {"s": 0, "drop": 0, "hit": 0, "gold": 0}
for qid, q in rows:
    res, dropped, kx = answer(q)
    rec = {"metadata": {"team_id": a.team, "submission_id": a.run, "info_need_id": qid, "info_need": q}, **res}
    out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush()
    got = set(re.findall(r"PMID:\s*(\d+)", json.dumps(res["references"])))
    tot["s"] += len(res["sentences"]); tot["drop"] += dropped
    if qid in gold: tot["hit"] += len(got & gold[qid]); tot["gold"] += len(gold[qid])
    print(qid, "sent", len(res["sentences"]), "dropped", dropped, "refs", len(res["references"]), "gold-hit", len(got & gold.get(qid, set())), flush=True)
print("SUMMARY", json.dumps(tot), "gold-ref recall %.2f" % (tot["hit"] / tot["gold"]) if tot["gold"] else "")
