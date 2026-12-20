#!/usr/bin/env python3
"""Fetch one .pubmed-spark file, verify md5, parse to compact jsonl.gz, delete the xml.gz."""
import gzip, hashlib, json, os, sys, urllib.request, time
import xml.etree.ElementTree as ET
BASE = "https://ftp.ncbi.nlm.nih.gov/pubmed/.pubmed-spark/"
RAW, OUT = sys.argv[1], sys.argv[2]
def text(e):
    return "".join(e.itertext()).strip() if e is not None else ""
def get(url, dst):
    for i in range(5):
        try:
            urllib.request.urlretrieve(url, dst); return
        except Exception as ex:
            time.sleep(5 * (i + 1)); err = ex
    raise err
def one(name):
    out = os.path.join(OUT, name.replace(".xml.gz", ".jsonl.gz"))
    if os.path.exists(out): return "skip"
    raw = os.path.join(RAW, name)
    for attempt in range(3):
        get(BASE + name, raw); get(BASE + name + ".md5", raw + ".md5")
        want = open(raw + ".md5").read().strip().split()[-1]
        if hashlib.md5(open(raw, "rb").read()).hexdigest() == want: break
    else:
        raise SystemExit("md5 fail " + name)
    n = 0; tmp = out + ".tmp"
    with gzip.open(tmp, "wt") as f:
        for ev, el in ET.iterparse(gzip.open(raw), events=("end",)):
            if el.tag != "PubmedArticle": continue
            mc = el.find("MedlineCitation"); art = mc.find("Article")
            pmid = text(mc.find("PMID"))
            abst = " ".join(text(a) for a in art.findall("Abstract/AbstractText"))
            y = text(art.find("Journal/JournalIssue/PubDate/Year")) or text(art.find("Journal/JournalIssue/PubDate/MedlineDate"))[:4]
            auth = []
            for a in art.findall("AuthorList/Author"):
                ln = text(a.find("LastName")) or text(a.find("CollectiveName"))
                ini = text(a.find("Initials"))
                if ln: auth.append((ln + " " + ini).strip())
            ids = {i.get("IdType"): text(i) for i in el.findall("PubmedData/ArticleIdList/ArticleId")}
            rec = {"pmid": pmid, "title": text(art.find("ArticleTitle")), "abstract": abst, "year": y,
                   "authors": auth, "journal": text(art.find("Journal/Title")),
                   "mesh": [text(m.find("DescriptorName")) for m in mc.findall("MeshHeadingList/MeshHeading")],
                   "pubtypes": [text(p) for p in art.findall("PublicationTypeList/PublicationType")],
                   "pmc": ids.get("pmc", ""), "doi": ids.get("doi", "")}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
            el.clear()
    os.rename(tmp, out); os.remove(raw); os.remove(raw + ".md5")
    return n
if __name__ == "__main__":
    for name in sys.argv[3:]:
        print(name, one(name), flush=True)
