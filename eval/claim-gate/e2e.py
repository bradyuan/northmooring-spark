"""End-to-end plumbing test for t2.py: tiny real indexes (SciFact abstracts) + a stub model that sends good, false and broken
replies on purpose. Tests the code path, not answer quality.
usage: e2e.py SRC_DIR SCIFACT_DIR WORK_DIR [t1|t2]"""
import http.server, json, os, pathlib, re, subprocess, sys, threading
import tantivy
T1 = sys.argv[4:] == ["t1"]; S, D, W = map(pathlib.Path, sys.argv[1:4]); W.mkdir(parents=True, exist_ok=True)
docs = [json.loads(l) for l in open(D / "corpus.jsonl")]
def index(path, raw, txt, rows):
    b = tantivy.SchemaBuilder()
    for f in raw: b.add_text_field(f, stored=True, tokenizer_name="raw")
    for f in txt: b.add_text_field(f, stored=True, tokenizer_name="en_stem")
    os.makedirs(path, exist_ok=True); ix = tantivy.Index(b.build(), path=str(path)); w = ix.writer(heap_size=100_000_000, num_threads=2)
    w.delete_all_documents()
    for r in rows: w.add_document(tantivy.Document(**r))
    w.commit(); w.wait_merging_threads()
full = lambda d: " ".join(x.strip() for x in d["abstract"])
index(W / "p", ("pmid", "year", "pmc", "doi"), ("title", "abstract", "authors", "journal", "mesh", "pubtypes"),
      [dict(pmid=str(d["doc_id"]), year="2015", pmc="", doi="", title=d["title"], abstract=full(d), authors="A B ; C D", journal="J", mesh="", pubtypes="") for d in docs])
index(W / "c", ("pid", "pmcid", "pmid"), ("text",), [dict(pid=f"PMC{d['doc_id']}#0", pmcid=f"PMC{d['doc_id']}", pmid=str(d["doc_id"]), text=full(d)) for d in docs[:500]])
mode = {"i": -1}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        p = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["prompt"]
        if "biomedical librarian" in p:
            mode["i"] += 1; r = [{"candidates": [{"title": docs[3]["title"], "first_author": "B", "year": 2015, "pmid": str(docs[3]["doc_id"])}]}, [1], {"candidates": None}, {"candidates": [None, {"title": None, "year": None}, "x"]}, {}][mode["i"] % 5]
        elif "6 short keyword queries" in p: r = [{"queries": ["insulin"], "year_from": 1900, "year_to": 2026}, ["x"], {"queries": None}, {"queries": [None, 5, "T cell"], "year_from": "a"}, {}][mode["i"] % 5]
        elif "EXACT article title" in p: r = [{"titles": [docs[3]["title"]]}, [2], {"titles": None}, {"titles": [None]}, {}][mode["i"] % 5]
        elif "Rank the best 5" in p: r = [{"ranked": [0, 1]}, [0], {"ranked": None}, {"ranked": ["a", 10**6, True]}, {}][mode["i"] % 5]
        elif "keyword search queries" in p:
            mode["i"] += 1; r = [{"queries": ["insulin signaling"]}, ["not", "a", "dict"], {"queries": None}, {"queries": [1, None, "T cells"]}, {}][mode["i"] % 5]
        elif "Claim:" in p: r = {"verdict": "CONTRADICTED"} if "FALSE" in p else {"verdict": "SUPPORTED"}
        else:
            quote = next(s for s in re.split(r"(?<=[.!?])\s+", p.split("[P1] ")[1].split("[P2]")[0]) if len(s) > 40)
            c = [{"p": "P1", "excerpt": quote}]
            r = [{"sentences": [{"text": quote, "cites": c}, {"text": "FALSE claim.", "cites": c}, {"text": "Invented 987654 patients.", "cites": c},
                                {"text": "No such quote.", "cites": [{"p": "P1", "excerpt": "zzzz qqqq this text is in no paper at all"}]}, {"text": "Bad ref.", "cites": [{"p": "P99", "excerpt": quote}]}]},
                 [1, 2], {"sentences": "oops"}, {"sentences": [None, {"text": quote, "cites": c}, {"text": 5}]}, {"sentences": [{"text": "x", "cites": "P1"}]}][mode["i"] % 5]
        out = json.dumps({"response": json.dumps(r)}).encode(); self.send_response(200); self.end_headers(); self.wfile.write(out)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
(W / "q.jsonl").write_text("".join(json.dumps({"id": f"q{i}", "q": q}) + "\n" for i, q in enumerate(
    ["How does insulin signaling affect aging?", "What drives T cell exhaustion?", "Does aspirin prevent stroke?", "How do macrophages differ?", "What regulates autophagy?"])))
cmd = [str(S / "t1.py"), str(W / "p")] if T1 else [str(S / "t2.py"), str(W / "p"), str(W / "c")]
r = subprocess.run([sys.executable, *cmd, str(W / "q.jsonl"), str(W / "o.jsonl"), "--ollama", f"http://127.0.0.1:{srv.server_port}"], capture_output=True, text=True, timeout=100)
print(r.stdout[-1800:], r.stderr[-1500:]); n = sum(1 for _ in open(W / "o.jsonl")) if (W / "o.jsonl").exists() else 0
print("exit", r.returncode, "· records written", n, "of 5")
if T1:
    ids = {str(d["doc_id"]) for d in docs}; got = [json.loads(l)["response"] for l in open(W / "o.jsonl")] if n else []
    print("all returned IDs exist in the index:", bool(got) and all(x.replace("PMID: ", "") in ids for g in got for x in g), "· answers", [len(g) for g in got]); sys.exit(r.returncode or n != 5)
v = subprocess.run([sys.executable, str(S / "validate_t2.py"), str(W / "o.jsonl"), str(W / "c"), str(W / "p")], capture_output=True, text=True); print(v.stdout, v.stderr[-500:])
sys.exit(r.returncode or v.returncode or n != 5)
