#!/usr/bin/env python3
"""Passage-level BM25 (tantivy) over the PMC text: passages = consecutive paragraphs merged to ~1,200 chars.
usage: pmc_index.py PMCDIR IDX"""
import glob, gzip, json, os, sys, time
import tantivy
D, IDX = sys.argv[1], sys.argv[2]
sb = tantivy.SchemaBuilder()
for f in ("pid", "pmcid", "pmid"): sb.add_text_field(f, stored=True, tokenizer_name="raw")
sb.add_text_field("text", stored=True, tokenizer_name="en_stem")
os.makedirs(IDX, exist_ok=True)
ix = tantivy.Index(sb.build(), path=IDX); w = ix.writer(heap_size=8_000_000_000, num_threads=12)
n = 0; t = time.time()
for path in sorted(glob.glob(D + "/pmc-*.jsonl.gz")):
    for line in gzip.open(path, "rt"):
        r = json.loads(line); buf = []; k = 0
        for p in r["paras"] + [None]:
            if p is not None: buf.append(p)
            if buf and (p is None or sum(map(len, buf)) >= 1200):
                w.add_document(tantivy.Document(pid=f'{r["pmcid"]}#{k}', pmcid=r["pmcid"], pmid=r["pmid"], text="\n\n".join(buf)))
                buf = []; k += 1; n += 1
    print(path, n, int(time.time() - t), flush=True)
w.commit(); w.wait_merging_threads(); print("passages", n, flush=True)
