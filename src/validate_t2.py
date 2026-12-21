#!/usr/bin/env python3
"""Deterministic T2 submission check: schema, citation ids resolve, every excerpt is a verbatim substring of its source.
usage: validate_t2.py run.jsonl [PMC_IDX PUBMED_IDX]  (indexes optional: enables the verbatim-source check)"""
import json, re, sys
ws = lambda s: re.sub(r"\s+", " ", s or "").strip()
bad = 0; n = 0
src = None
if len(sys.argv) > 3:
    import tantivy
    C = tantivy.Index.open(sys.argv[2]); C.reload(); CS = C.searcher(); P = tantivy.Index.open(sys.argv[3]); P.reload(); PS = P.searcher()
    def g(d, f): v = d.get_all(f) if hasattr(d, "get_all") else d[f]; return v[0] if v else ""
    def src(rid):
        t = []
        for pm in re.findall(r"PMID:\s*(\d+)", rid):
            for _, ad in PS.search(P.parse_query(f'pmid:"{pm}"', ["pmid"]), 1).hits: d = PS.doc(ad); t.append(g(d, "title") + " " + g(d, "abstract"))
        for pc in re.findall(r"PMCID:\s*(PMC\d+)", rid):
            for _, ad in CS.search(C.parse_query(f'pmcid:"{pc}"', ["pmcid"]), 500).hits: t.append(g(CS.doc(ad), "text"))
        return ws(" ".join(t))
for i, l in enumerate(open(sys.argv[1])):
    n += 1; r = json.loads(l); err = []
    for k in ("metadata", "response_str", "sentences", "references"):
        if k not in r: err.append("missing " + k)
    m = r.get("metadata", {})
    for k in ("team_id", "submission_id", "info_need_id", "info_need"):
        if not m.get(k): err.append("metadata." + k)
    if not r.get("sentences"): err.append("empty answer")
    ids = {x.get("reference_id") for x in r.get("references", [])}
    for j, s in enumerate(r.get("sentences", [])):
        (key, v), = s.items()
        if key != f"sentence{j+1}": err.append("sentence key " + key)
        if not set(v.get("supported_citations", [])) <= ids: err.append(key + " cites unknown ref")
        if re.search(r"\[\d+\]", v.get("text", "")): err.append(key + " has inline marker")
    for x in r.get("references", []):
        if not re.search(r"PMID: \d+|PMCID: PMC\d+", x.get("record_id", "")): err.append("ref id " + str(x.get("reference_id")))
        if src:
            s = src(x["record_id"])
            for e in x.get("ref_excerpt", "").split(" ... "):
                if ws(e) not in s: err.append(f'ref {x["reference_id"]} excerpt not verbatim')
    if err: bad += 1; print(m.get("info_need_id"), err)
print(f"{n - bad}/{n} records valid")
sys.exit(1 if bad else 0)
