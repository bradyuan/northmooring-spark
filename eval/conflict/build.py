#!/usr/bin/env python3
"""usage: build.py questions.jsonl OUT -> the 48 named papers, pooled, as one PubMed index and one passage index (abstracts)."""
import gzip, hashlib, json, os, pathlib, subprocess, sys, urllib.parse, urllib.request
H = pathlib.Path(__file__).resolve().parents[2] / "src"; O = pathlib.Path(sys.argv[2])
Q = [json.loads(l) for l in open(sys.argv[1])]; ids = sorted({p for q in Q for p in q["pmids"]})
for d in ("raw", "j", "pmc"): (O / d).mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(H)); sys.argv = ["x", str(O / "raw"), str(O / "j")]
import parse_pubmed as pp
blob = gzip.compress(urllib.request.urlopen("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
    urllib.parse.urlencode({"db": "pubmed", "retmode": "xml", "id": ",".join(ids)}).encode(), timeout=60).read())
pp.get = lambda url, dst: open(dst, "wb").write(hashlib.md5(blob).hexdigest().encode() if dst.endswith(".md5") else blob)
print("parsed", pp.one("named.xml.gz"))
R = [json.loads(l) for l in gzip.open(O / "j/named.jsonl.gz", "rt")]
assert {r["pmid"] for r in R} == set(ids) and all(len(r["abstract"]) > 300 for r in R), "a named paper is missing or has no abstract"
print("longer than 1800 characters with title:", sum(len(r["title"]) + 2 + len(r["abstract"]) > 1800 for r in R), "of", len(R))
# the passage index needs at least one document; an off-topic line that no question matches
with gzip.open(O / "pmc/pmc-000.jsonl.gz", "wt") as f: f.write(json.dumps({"pmcid": "PMC0", "pmid": "", "paras": ["zzz placeholder"]}) + "\n")
for s, x in (("build_index", ["j", "idx"]), ("pmc_index", ["pmc", "pmcidx"])):
    subprocess.run([sys.executable, H / (s + ".py"), *(O / y for y in x)], check=True)
