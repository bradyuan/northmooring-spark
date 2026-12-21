#!/usr/bin/env python3
"""Small stand-in corpus for a Task 2 test: PubMed search results for hand-written topic queries (all questions pooled, so each
question's papers are distractors for the others) + open PMC full text for some of them. Retrieval is EASIER here than on the
full 39M-record index. The sample answers' references are never added by hand.
usage: corpus.py questions.jsonl OUT [per_query] [pmc_per_topic]"""
import gzip, hashlib, json, os, pathlib, re, ssl, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H.parents[1] / "src"))
qf, O = sys.argv[1], pathlib.Path(sys.argv[2]); N = int((sys.argv[3:] or [150])[0]); K = int((sys.argv[4:] or [30])[0])
sys.argv = ["x", str(O / "raw"), str(O / "j")]
import parse_pubmed as pp
for d in ("raw", "j", "pmc"): (O / d).mkdir(parents=True, exist_ok=True)
E = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
CTX = ssl.create_default_context()  # shared: loading the CA bundle per request costs about a second of CPU
def get(u, data=None):
    for k in range(5):
        try: return urllib.request.urlopen(u, data, timeout=60, context=CTX).read()
        except Exception as e:
            if 'CERTIFICATE' in str(e): raise SystemExit('no CA bundle: set SSL_CERT_FILE') from None
            err = e; time.sleep(2 ** k)
    raise err
top = []
for r in map(json.loads, open(qf)):
    ids = []
    for t in r["topics"]:
        o = json.loads(get(E + "esearch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "retmode": "json", "sort": "relevance", "retmax": N, "term": t})))
        ids += o["esearchresult"]["idlist"]; time.sleep(0.4)
    top.append(list(dict.fromkeys(ids)))
allid = list(dict.fromkeys(i for t in top for i in t)); arts = []
for i in range(0, len(allid), 200):
    x = get(E + "efetch.fcgi", urllib.parse.urlencode({"db": "pubmed", "retmode": "xml", "id": ",".join(allid[i:i + 200])}).encode()).decode()
    arts += re.findall(r"<PubmedArticle>.*?</PubmedArticle>", x, re.S); time.sleep(0.4)
blob = gzip.compress(("<S>" + "".join(arts) + "</S>").encode())
pp.get = lambda url, dst: open(dst, "wb").write(hashlib.md5(blob).hexdigest().encode() if dst.endswith(".md5") else blob)
print("records asked", len(allid), "parsed", pp.one("proxy.xml.gz"))
R = {r["pmid"]: r for r in map(json.loads, gzip.open(O / "j/proxy.jsonl.gz", "rt"))}
B = "https://pmc-oa-opendata.s3.amazonaws.com/"
def full(pid):
    pmc = R[pid]["pmc"]
    try:
        ks = re.findall(r"<Key>([^<]+\.txt)</Key>", get(f"{B}?list-type=2&prefix={pmc}.").decode())
        if not ks: return None
        t = get(B + max(ks, key=lambda k: int(re.search(r"\.(\d+)/", k).group(1)))).decode("utf-8", "replace")
    except Exception: return None
    ps = [p.strip() for p in re.split(r"\n\s*\n", t)]  # same paragraph rule as src/pmc_fetch.py
    return {"pmcid": pmc, "pmid": pid, "paras": [p for p in ps if len(p) >= 60 and not re.match(r"^[=\-]{5,}$", p)]}
pick = list(dict.fromkeys(i for t in top for i in [x for x in t if R.get(x, {}).get("pmc")][:K]))
with ThreadPoolExecutor(16) as ex: got = [r for r in ex.map(full, pick) if r]
with gzip.open(O / "pmc/pmc-000.jsonl.gz", "wt") as f: [f.write(json.dumps(r) + "\n") for r in got]
print("PMC full texts", len(got), "of", len(pick), "tried")
for r, t in zip(map(json.loads, open(qf)), top): print(r["id"], "records", len(t), "sample refs in corpus", sum(x in R for x in r["sample_refs"]), "of", len(r["sample_refs"]))
