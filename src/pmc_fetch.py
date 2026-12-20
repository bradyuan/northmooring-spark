#!/usr/bin/env python3
"""Fetch the SPARK PMC component (Challenge_PMCIDs.txt) as plain text from the PMC Cloud S3 bucket (no login).
Latest version per PMCID from the bucket's daily inventory; text split into exact paragraphs (excerpts must match verbatim).
usage: pmc_fetch.py Challenge_PMCIDs.txt OUTDIR [--threads 48]"""
import csv, gzip, io, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
B = "https://pmc-oa-opendata.s3.amazonaws.com/"
ids_file, out = sys.argv[1], sys.argv[2]
T = int(sys.argv[sys.argv.index("--threads") + 1]) if "--threads" in sys.argv else 48
os.makedirs(out, exist_ok=True)
def get(u, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(u, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
        except Exception: pass
        time.sleep(2 ** k)
    return None
want = {l.strip() for l in open(ids_file) if l.strip()}
print("want", len(want), flush=True)
# 1) inventory -> latest version per PMCID
lst = get(B + "?list-type=2&prefix=inventory-reports/pmc-oa-opendata/metadata/2&max-keys=1000").decode()
man = sorted(re.findall(r"<Key>([^<]*manifest\.json)</Key>", lst))[-1]
files = json.loads(get(B + man))["files"]
ver = {}
for f in files:
    for row in csv.reader(io.StringIO(gzip.decompress(get(B + f["key"])).decode())):
        m = re.match(r"metadata/(PMC\d+)\.(\d+)\.json$", row[1])
        if m and m.group(1) in want: ver[m.group(1)] = max(ver.get(m.group(1), 0), int(m.group(2)))
print("inventory", man, "matched", len(ver), "missing", len(want - set(ver)), flush=True)
HDR = re.compile(r"^(PMID|DOI|PMCID):\s*(\S+)", re.M)
def parse(pmc, txt):
    meta = dict((k.lower(), v) for k, v in HDR.findall(txt[:4000]))
    paras = [p.strip() for p in re.split(r"\n\s*\n", txt)]
    paras = [p for p in paras if len(p) >= 60 and not re.match(r"^[=\-]{5,}$", p)]
    return {"pmcid": pmc, "pmid": meta.get("pmid", ""), "paras": paras}
def one(pmc):
    v = ver[pmc]; b = get(f"{B}{pmc}.{v}/{pmc}.{v}.txt")
    return parse(pmc, b.decode("utf-8", "replace")) if b else None
ids = sorted(ver); shard = 0; t = time.time(); n = 0
with ThreadPoolExecutor(T) as ex:
    for i in range(0, len(ids), 10000):
        path = f"{out}/pmc-{shard:03d}.jsonl.gz"; shard += 1
        if os.path.exists(path): continue
        tmp = path + ".tmp"
        with gzip.open(tmp, "wt") as w:
            for r in ex.map(one, ids[i:i + 10000]):
                if r: w.write(json.dumps(r) + "\n"); n += 1
        os.rename(tmp, path)
        print(path, n, int(time.time() - t), flush=True)
print("done", n, flush=True)
