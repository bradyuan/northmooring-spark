"""Held-out proxy test: does a citation count help rerank known-item candidates?
Proxy, not the real system: PubMed E-utilities relevance search instead of BM25, qwen3:8b instead of qwen3:32b, iCite counts instead of in-corpus counts.
Variants fixed before scoring: A = production rerank prompt; B = same prompt + 'cited N'; C = A and citation rank fused by reciprocal rank (k=2); D = citation order alone."""
import json,re,time,sys,urllib.request,urllib.parse,os,xml.etree.ElementTree as ET
H=os.path.dirname(os.path.abspath(__file__)); E="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
import subprocess,threading
from concurrent.futures import ThreadPoolExecutor
_l=threading.Lock(); _w=threading.Lock(); _t=[0.0]
def get(u,data=None):
    """curl (system trust store, verification on); at most ~2.8 requests/s in total, NCBI's no-key limit is 3"""
    for i in range(5):
        with _l:
            time.sleep(max(0,_t[0]+.36-time.time())); _t[0]=time.time()
        r=subprocess.run(["curl","-sS","--fail","-m","40",*(["--data-binary","@-"] if data else []),u],input=data,capture_output=True)
        if r.returncode==0 and r.stdout: return r.stdout
        time.sleep(1.5*(i+1))
    raise RuntimeError(r.stderr.decode()[:200])
norm=lambda s:re.sub(r"[^a-z0-9 ]"," ",(s or "").lower()).split()
def es(t,n=10,field=""):
    t=" ".join(w for w in norm(t) if len(w)>1)
    if not t: return []
    return json.loads(get(E+"esearch.fcgi?"+urllib.parse.urlencode(dict(db="pubmed",retmode="json",sort="relevance",retmax=n,term=t+field))))["esearchresult"].get("idlist",[])
tx=lambda e:"".join(e.itertext()).strip() if e is not None else ""
def fetch(ids):
    r={}
    if not ids: return r
    for el in ET.fromstring(get(E+"efetch.fcgi",urllib.parse.urlencode(dict(db="pubmed",retmode="xml",id=",".join(ids))).encode())).findall("PubmedArticle"):
        mc=el.find("MedlineCitation"); a=mc.find("Article"); p=tx(mc.find("PMID"))
        r[p]=dict(pmid=p,title=tx(a.find("ArticleTitle")),abstract=" ".join(tx(x) for x in a.findall("Abstract/AbstractText")),
          year=tx(a.find("Journal/JournalIssue/PubDate/Year")) or tx(a.find("Journal/JournalIssue/PubDate/MedlineDate"))[:4],journal=tx(a.find("Journal/Title")),
          author=(tx(a.find("AuthorList/Author/LastName")) or tx(a.find("AuthorList/Author/CollectiveName"))),types="; ".join(tx(x) for x in a.findall("PublicationTypeList/PublicationType")))
    return r
def cites(ids):
    d=json.loads(get("https://icite.od.nih.gov/api/pubs?fl=pmid,citation_count&pmids="+",".join(ids)))["data"]
    return {str(x["pmid"]):x.get("citation_count") or 0 for x in d}
def ask(p):
    b=json.dumps(dict(model="qwen3:8b",prompt=p,stream=False,format="json",think=False,options=dict(temperature=0,num_ctx=8192))).encode()
    try: return json.loads(json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate",b,{"Content-Type":"application/json"}),timeout=240).read())["response"])
    except Exception as e: print("llm err",e,file=sys.stderr); return {}
def rerank(q,docs,c=None):
    L="\n".join("[%d] %s (%s; %s; %s; %s%s) | %s"%(i,d["title"],d["year"],d["journal"][:50],d["author"],d["types"][:50],"; cited %d"%c.get(d["pmid"],0) if c is not None else""," ".join(d["abstract"].split()[:25])) for i,d in enumerate(docs))
    o=ask("Request: "+q+"\nCandidate PubMed records (title; year; journal; first author; type"+("; times cited" if c is not None else "")+" | abstract start):\n"+L+"\nWhich records are the specific paper the request asks for? Rank the best 5 by likelihood. For a discovery or landmark, the earliest original report comes first; for a trial, the primary results paper (not design papers, secondary or post-hoc analyses). "+("A landmark paper is usually cited far more than its follow-ups. " if c is not None else "")+'Return ONLY JSON {"ranked":[indices]}.')
    out=[]
    for i in o.get("ranked",[]) if isinstance(o,dict) else []:
        if isinstance(i,int) and 0<=i<len(docs) and i not in out: out.append(i)
    return [docs[i]["pmid"] for i in out]
if __name__=="__main__":
    t0=time.time(); done={json.loads(l)["q"] for l in open(H+"/runs.jsonl")} if os.path.exists(H+"/runs.jsonl") else set()
    def one(line):
        q,title=line.rstrip("\n").split("\t")
        if q in done: return
        cand=fetch(es(title,20,"[ti]") or es(title,20))
        gold=[p for p,d in cand.items() if norm(d["title"])==norm(title)]
        o=ask('You search PubMed for the one specific paper this request describes. Return ONLY JSON {"queries":[4 short keyword queries, 3-7 words],"titles":[2 guesses of the exact article title]}.\nRequest: '+q)
        qs=[x for x in (o.get("queries") or [])[:4]+(o.get("titles") or [])[:2] if isinstance(x,str)]
        hits=[es(x) for x in qs]+[es(re.sub(r"(?i)^which (paper|trial|study|report)( first)?","",q))]
        pool=[]
        for k in range(10):
            for h in hits:
                if k<len(h) and h[k] not in pool and len(pool)<30: pool.append(h[k])
        D=fetch(pool); docs=[D[p] for p in pool if p in D and not re.search("erratum|retraction of",D[p]["types"].lower())]
        c=cites([d["pmid"] for d in docs]) if docs else {}
        A=rerank(q,docs) if docs else []; B=rerank(q,docs,c) if docs else []
        rec=dict(q=q,title=title,gold=gold,pool=[d["pmid"] for d in docs],cites=c,A=A,B=B)
        with _w: open(H+"/runs.jsonl","a").write(json.dumps(rec)+"\n")
        print(round(time.time()-t0),len(gold),"inpool",any(g in rec["pool"] for g in gold),"A",next((i+1 for i,p in enumerate(A) if p in gold),0),"B",next((i+1 for i,p in enumerate(B) if p in gold),0),q[:70],flush=True)
    def safe(l):
        try: one(l)
        except Exception as e: print("FAILED",repr(e)[:200],l[:60],flush=True)
    with ThreadPoolExecutor(3) as ex: list(ex.map(safe,open(H+"/questions.tsv")))
