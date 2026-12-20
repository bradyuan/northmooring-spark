#!/usr/bin/env python3
"""BM25 (tantivy) index over the SPARK PubMed jsonl; newest file wins on duplicate PMIDs."""
import glob, gzip, json, os, sys, time
import tantivy
J, IDX = sys.argv[1], sys.argv[2]
sb = tantivy.SchemaBuilder()
sb.add_text_field("pmid", stored=True, tokenizer_name="raw")
for f in ("title", "abstract", "authors", "journal", "mesh", "pubtypes"):
    sb.add_text_field(f, stored=True, tokenizer_name="en_stem")
sb.add_text_field("year", stored=True, tokenizer_name="raw")
sb.add_text_field("pmc", stored=True, tokenizer_name="raw")
sb.add_text_field("doi", stored=True, tokenizer_name="raw")
schema = sb.build()
os.makedirs(IDX, exist_ok=True)
ix = tantivy.Index(schema, path=IDX)
w = ix.writer(heap_size=8_000_000_000, num_threads=12)
seen = set(); n = 0; t = time.time()
for path in sorted(glob.glob(J + "/*.jsonl.gz"), reverse=True):
    for line in gzip.open(path, "rt"):
        r = json.loads(line); p = int(r["pmid"])
        if p in seen: continue
        seen.add(p)
        w.add_document(tantivy.Document(pmid=r["pmid"], title=r["title"], abstract=r["abstract"],
            authors=" ; ".join(r["authors"]), journal=r["journal"], mesh=" ; ".join(r["mesh"]),
            pubtypes=" ; ".join(r["pubtypes"]), year=r["year"], pmc=r["pmc"], doi=r["doi"]))
        n += 1
    print(path, n, int(time.time() - t), flush=True)
w.commit(); w.wait_merging_threads()
print("indexed", n, flush=True)
