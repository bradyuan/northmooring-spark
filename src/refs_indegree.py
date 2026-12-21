#!/usr/bin/env python3
"""In-corpus citation counts from the SPARK PubMed snapshot itself (no outside data).
map:   refs_indegree.py map OUTDIR FILE...   stream each .xml.gz, md5-check, write one .npz of cited PMIDs per file; nothing unpacked to disk
merge: refs_indegree.py merge OUTDIR OUT.npy  OUT[pmid] = number of snapshot records whose reference list holds pmid"""
import glob, gzip, hashlib, os, re, sys, time, urllib.request
import numpy as np
BASE = "https://ftp.ncbi.nlm.nih.gov/pubmed/.pubmed-spark/"
ART = re.compile(rb"<PubmedArticle>.*?</PubmedArticle>", re.S)
PM = re.compile(rb"<PMID[^>]*>(\d+)</PMID>")
REF = re.compile(rb"<Reference>.*?</Reference>", re.S)
RID = re.compile(rb'<ArticleId IdType="pubmed">\s*(\d+)\s*</ArticleId>')
def edges(xml):
    """(citing, cited) pairs, one per distinct cited PMID per citing record, self-citations dropped"""
    a, b = [], []
    for m in ART.finditer(xml):
        t = m.group(); p = int(PM.search(t).group(1)); s = set()
        for r in REF.finditer(t):
            x = RID.search(r.group())
            if x and len(x.group(1)) <= 8: s.add(int(x.group(1)))
        s.discard(p); a += [p] * len(s); b += s
    return np.array(a, dtype=np.int32), np.array(b, dtype=np.int32)
def fetch(u):
    for i in range(5):
        try: return urllib.request.urlopen(u, timeout=300).read()
        except Exception as e: err = e; time.sleep(5 * (i + 1))
    raise err
if __name__ == "__main__":
    out = sys.argv[2]
    if sys.argv[1] == "map":
        os.makedirs(out, exist_ok=True)
        for n in sys.argv[3:]:
            dst = os.path.join(out, os.path.basename(n).replace(".xml.gz", ".npz"))
            if os.path.exists(dst): continue
            if os.path.exists(n): gz = open(n, "rb").read()
            else:
                for _ in range(3):
                    gz = fetch(BASE + n)
                    if hashlib.md5(gz).hexdigest() == fetch(BASE + n + ".md5").decode().split()[-1]: break
                else: sys.exit("md5 fail " + n)
            a, b = edges(gzip.decompress(gz))
            np.savez_compressed(dst + ".tmp.npz", citing=a, cited=b); os.rename(dst + ".tmp.npz", dst); print(n, len(b), flush=True)
    else:
        # a record can appear in more than one file (updates): count each (citing, cited) pair once
        A, B = [], []
        for f in sorted(glob.glob(os.path.join(out, "*.npz"))):
            if f.endswith(".tmp.npz"): continue
            z = np.load(f); A.append(z["citing"]); B.append(z["cited"])
        k = np.unique(np.concatenate(A).astype(np.int64) << 32 | np.concatenate(B).astype(np.int64))
        c = np.bincount(k & 0xFFFFFFFF).astype(np.int32); np.save(sys.argv[3], c)
        print("pairs", len(k), "cited pmids", int((c > 0).sum()), "max", int(c.max()), "at", int(c.argmax()))
