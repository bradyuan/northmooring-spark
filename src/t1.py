#!/usr/bin/env python3
"""SPARK PubMed T1 known-item retrieval: open LLM recall -> BM25 lookup -> deterministic verify.
usage: t1.py IDX questions.jsonl out.jsonl [--ollama http://host:11434] [--model qwen3:32b] [--resolve]"""
import argparse, json, os, re, sys, urllib.request, difflib
import tantivy
ap = argparse.ArgumentParser()
ap.add_argument("idx"); ap.add_argument("qs"); ap.add_argument("out", nargs="?")
ap.add_argument("--ollama", default="http://127.0.0.1:11434"); ap.add_argument("--model", default="qwen3:32b")
ap.add_argument("--resolve", action="store_true", help="resolve dev gold PMIDs from titles, then exit")
ap.add_argument("--n", type=int, default=5); ap.add_argument("--team", default="northmooring"); ap.add_argument("--run", default="northmooring-t1-r4")
ap.add_argument("--cites", help="cites.npy from refs_indegree.py: in-corpus citation counts")
ap.add_argument("--cite-mode", choices=["prompt", "fuse"], default="fuse", help="prompt = show counts to the reranker; fuse = reciprocal-rank fusion of LLM order and citation order")
a = ap.parse_args()
CN = None
if a.cites:
    import numpy as np
    CN = np.load(a.cites, mmap_mode="r")
def ncite(d):
    p = int(g(d, "pmid") or 0)
    return int(CN[p]) if CN is not None and p < len(CN) else 0
def fuse(order, docs, k=2):
    """order = LLM ranking (indices into docs); fused with the citation ranking by 1/(k+rank)"""
    s = {}
    for L in (order, sorted(range(len(docs)), key=lambda i: -ncite(docs[i]))):
        for r, i in enumerate(L): s[i] = s.get(i, 0) + 1 / (k + r + 1)
    return sorted(s, key=lambda i: -s[i])
ix = tantivy.Index.open(a.idx); ix.reload(); S = ix.searcher()
norm = lambda s: re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split()
def sim(x, y): return difflib.SequenceMatcher(None, " ".join(norm(x)), " ".join(norm(y))).ratio()
def safe(s): return " ".join(w for w in norm(s) if len(w) > 1)
def search(text, fields, k=20):
    t = safe(text)
    if not t: return []
    q = ix.parse_query(t, fields)
    return [(sc, S.doc(ad)) for sc, ad in S.search(q, k).hits]
def g(d, f): v = d.get_all(f) if hasattr(d, "get_all") else d[f]; return v[0] if v else ""
BAD = {"erratum", "published erratum", "retraction of publication"}  # letters/comments stay: official gold includes Letters (AlphaFold at CASP13)
def badtype(d): return any(t.strip().lower() in BAD for t in g(d, "pubtypes").split(";")) or g(d, "title").lower().startswith(("correction", "erratum"))
def score(c, d):
    s = sim(c.get("title", ""), g(d, "title"))
    yr = str(c.get("year", ""))[:4]; dy = g(d, "year")[:4]
    yok = bool(yr.isdigit() and dy.isdigit() and abs(int(yr) - int(dy)) <= 1)
    au = norm(c.get("first_author", ""))
    aok = bool(au) and au[-1] in norm(g(d, "authors").split(";")[0] if g(d, "authors") else "")
    return s, yok, aok
def lookup(c, loose=False):
    """candidate {title, first_author, year, pmid?} -> (conf, pmid, sim) verified deterministically, or None."""
    best, docs = None, []
    pm = str(c.get("pmid", "")).strip()
    if pm.isdigit(): docs += [d for _, d in search(pm, ["pmid"], 1)]
    docs += [d for _, d in search(c.get("title", ""), ["title"], 25)]
    docs += [d for _, d in search(c.get("title", "") + " " + c.get("first_author", ""), ["title", "authors", "abstract"], 25)]
    for d in docs:
        if badtype(d): continue
        s, yok, aok = score(c, d)
        ok = s >= 0.85 or (s >= 0.55 and yok and aok) or (loose and yok and aok and s >= 0.35)
        conf = s + (0.15 if yok else -0.3) + (0.15 if aok else 0)
        if ok and (best is None or conf > best[0]): best = (conf, g(d, "pmid"), s)
    return best
lst = lambda d, k: d[k] if isinstance(d, dict) and isinstance(d.get(k), list) else []
txt = lambda v: v if isinstance(v, str) else ""
def cand(c):
    """one model candidate -> plain strings, or None"""
    if not isinstance(c, dict) or not txt(c.get("title")): return None
    return {k: str(c.get(k)) if c.get(k) not in (None, "") else "" for k in ("title", "first_author", "year", "journal", "pmid")}
def ask(p, ctx=16384):
    body = json.dumps({"model": a.model, "prompt": p, "stream": False, "format": "json", "options": {"temperature": 0, "num_ctx": ctx, "num_predict": 1500}}).encode()
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(a.ollama + "/api/generate", body, {"Content-Type": "application/json"}), timeout=300).read())
        if r.get("done_reason") == "length": print("llm reply hit the length cap", file=sys.stderr)
        return json.loads(re.sub(r"<think>.*?</think>", "", r["response"], flags=re.S))
    except Exception as e:
        print("llm err", e, file=sys.stderr); return {}
def queries(q):
    p = ("You search PubMed for the one specific paper this request describes. Write 6 short keyword queries (3-8 words each) "
         "using the most distinctive terms: trial or study acronym, drug, gene, organism, method, first author surname, journal. "
         "At least two queries must use the vocabulary the ORIGINAL authors used in their title/abstract at the time (older or technical terms, "
         "e.g. the enzyme activity or assay name before the later popular name), and one must be the plain trial/paper name. "
         "Return ONLY JSON {\"queries\":[\"...\"],\"year_from\":1900,\"year_to\":2026} with a generous year window. /no_think\nRequest: " + q)
    o = ask(p); o = o if isinstance(o, dict) else {}
    return [x for x in lst(o, "queries") if txt(x)][:6], o.get("year_from"), o.get("year_to")
def titles(q):
    p = ("The request below describes one specific published biomedical paper. Write 4 different guesses of its EXACT article title, "
         "phrased the way the journal printed it at the time (e.g. 'A Randomized Trial of ...', 'Identification of a specific ... activity in ...', "
         "'... at CASP13'), using the original era's terminology. Return ONLY JSON {\"titles\":[\"...\"]}. /no_think\nRequest: " + q)
    return [t for t in lst(ask(p), "titles")[:4] if txt(t)]
def rerank(q, docs):
    show = CN is not None and a.cite_mode == "prompt"
    lines = "\n".join("[%d] %s (%s; %s; %s; %s%s) | %s" % (i, g(d, "title"), g(d, "year"), g(d, "journal")[:50], (g(d, "authors").split(";")[0]).strip(), g(d, "pubtypes")[:50], "; cited %d" % ncite(d) if show else "", " ".join(g(d, "abstract").split()[:35])) for i, d in enumerate(docs))
    p = ("Request: " + q + "\nCandidate PubMed records (title; year; journal; first author; type | abstract start):\n" + lines + "\nWhich records are the specific paper the request asks for? Rank the best 5 by likelihood. "
         "For a discovery or landmark, the earliest original report comes first; for a trial, the primary results paper (not design papers, secondary or post-hoc analyses). "
         + ("A landmark paper is usually cited far more than its follow-ups. " if show else "") +
         "Return ONLY JSON {\"ranked\":[indices]}. /no_think")
    o = ask(p); out = []
    for i in lst(o, "ranked"):
        if type(i) is int and 0 <= i < len(docs) and i not in out: out.append(i)
    return out
def llm(q):
    p = ("You are a biomedical librarian. Identify the specific published paper(s) that answer this request. "
         "Return ONLY JSON: {\"candidates\":[{\"title\":\"exact article title\",\"first_author\":\"surname\",\"year\":1234,\"journal\":\"...\",\"pmid\":\"\"}]} "
         "with up to 5 candidates, most likely first. Prefer the ORIGINAL primary research article (not a review, comment or later follow-up). "
         "Add \"pmid\" only if you are sure of it. /no_think\nRequest: " + q)
    return [c for c in map(cand, lst(ask(p), "candidates")) if c][:5]
rows = [json.loads(l) for l in open(a.qs)]
for r in rows:  # official files nest the question under "metadata"
    m = r.get("metadata", {}); r.setdefault("id", m.get("info_need_id")); r.setdefault("q", m.get("info_need"))
if a.resolve:
    for r in rows:
        if "resolve" in r and not r.get("gold"):
            b = lookup(r["resolve"]); r["gold"] = [b[1]] if b and b[2] >= 0.9 else []
            print(r["id"], r["gold"], b and round(b[2], 2))
    open(a.qs, "w").write("".join(json.dumps(r) + "\n" for r in rows)); sys.exit()
prev = {}
if os.path.exists(a.out):  # resume: keep finished questions of this same run id, drop a half-written last line
    for l in open(a.out):
        try: m = json.loads(l)["metadata"]
        except (ValueError, KeyError, TypeError): continue
        if m.get("submission_id") != a.run: sys.exit(f"{a.out} holds another run ({m.get('submission_id')}); move it away first")
        prev[m["info_need_id"]] = l if l.endswith("\n") else l + "\n"
    open(a.out, "w").writelines(prev.values())
    if prev: print("resume: kept", len(prev), "finished questions", flush=True)
out, rr, n = open(a.out, "a"), 0.0, 0
for r in rows:
    if r["id"] in prev:
        if r.get("gold"):
            ids = [x.replace("PMID: ", "") for x in json.loads(prev[r["id"]])["response"]]; n += 1
            rr += next((1 / (k + 1) for k, i in enumerate(ids) if i in r["gold"]), 0)
        continue
    ids, cs = [], llm(r["q"])
    for c in cs:
        b = lookup(c)
        if b and b[1] not in ids: ids.append(b[1])
    pool, seen, seen_titles = [], set(), set()
    def add(d):
        """one record per title: duplicate titles (follow-up letters reuse the original's title) resolve to the earliest primary record"""
        if badtype(d) or g(d, "pmid") in seen: return
        key = " ".join(norm(g(d, "title")))
        if key in seen_titles: return
        seen_titles.add(key)
        twins = [x for _, x in search(g(d, "title"), ["title"], 40) if " ".join(norm(g(x, "title"))) == key and not badtype(x)] or [d]
        yr = lambda x: int(g(x, "year")[:4]) if g(x, "year")[:4].isdigit() else 9999
        rep = min(twins, key=lambda x: (yr(x), "letter" in g(x, "pubtypes").lower() or "comment" in g(x, "pubtypes").lower()))
        for x in twins: seen.add(g(x, "pmid"))
        pool.append(rep)
    for i in ids: [add(d) for _, d in search(i, ["pmid"], 1)]
    qs, y0, y1 = queries(r["q"])
    for c in cs: qs.append(c.get("title", "") + " " + c.get("first_author", ""))
    hits = [[d for _, d in search(t, ["title"], 10)] for t in titles(r["q"])]
    hits += [[d for _, d in search(qq, ["title", "abstract", "mesh"], 15)] for qq in qs + [r["q"]]]
    for k in range(15):  # round-robin so every query feeds the pool
        for h in hits:
            if k < len(h) and len(pool) < 80:
                d = h[k]; dy = g(d, "year")[:4]
                if dy.isdigit() and isinstance(y0, int) and isinstance(y1, int) and not (y0 - 2 <= int(dy) <= y1 + 2): continue
                add(d)
    if r.get("gold"):
        gp = [k for k, d in enumerate(pool) if g(d, "pmid") in r["gold"]]
        print("   gold-in-pool:", gp[0] if gp else None, "pool", len(pool), flush=True)
    order = rerank(r["q"], pool[:80]) if pool else []
    if CN is not None and a.cite_mode == "fuse" and pool: order = fuse(order, pool[:80])
    ids = [g(pool[i], "pmid") for i in order] + [i for i in ids if i not in [g(pool[j], "pmid") for j in order]]
    for d in pool:
        if len(ids) >= a.n: break
        if g(d, "pmid") not in ids: ids.append(g(d, "pmid"))
    ids = ids[:a.n]
    out.write(json.dumps({"metadata": {"team_id": a.team, "submission_id": a.run, "info_need_id": r["id"], "info_need": r["q"]},
                          "response": ["PMID: " + i for i in ids]}) + "\n"); out.flush()
    if r.get("gold"):
        n += 1; rank = next((k + 1 for k, i in enumerate(ids) if i in r["gold"]), None)
        rr += 1 / rank if rank else 0
        print(r["id"], "hit@%s" % rank if rank else "miss", ids, r["gold"], flush=True)
        if not rank or rank > 1: print("   cands:", [(c.get("title", "")[:70], c.get("first_author"), c.get("year"), c.get("pmid")) for c in cs], flush=True)
if n: print("MRR %.3f over %d (top-%d)" % (rr / n, n, a.n))
