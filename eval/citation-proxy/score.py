import json,os,sys
H=os.path.dirname(os.path.abspath(__file__)); R=[json.loads(l) for l in open(H+"/runs.jsonl")]
if os.path.exists(H+"/gold.json"):
    G0=json.load(open(H+"/gold.json"))
    for r in R: r["gold"]=G0.get(r["q"],[])
def fuse(r):
    A=r["A"]; c=sorted(r["pool"],key=lambda p:-r["cites"].get(p,0)); s={}
    for L in (A,c):
        for i,p in enumerate(L): s[p]=s.get(p,0)+1/(2+i+1)
    return sorted(s,key=lambda p:-s[p])
V=dict(A=lambda r:r["A"],B=lambda r:r["B"],C=fuse,D=lambda r:sorted(r["pool"],key=lambda p:-r["cites"].get(p,0)))
def rr(L,g): return next((1/(i+1) for i,p in enumerate(L[:5]) if p in g),0)
G=[r for r in R if r["gold"]]; P=[r for r in G if set(r["gold"])&set(r["pool"])]
print("questions",len(R),"gold resolved",len(G),"gold in pool",len(P))
for v,f in V.items():
    x=[rr(f(r),r["gold"]) for r in G]; a=[rr(r["A"],r["gold"]) for r in G]
    print(v,"MRR %.3f"%(sum(x)/len(x)),"hit@1",sum(i==1 for i in x),"in-pool MRR %.3f"%(sum(rr(f(r),r["gold"]) for r in P)/len(P)),"better/worse than A",sum(i>j for i,j in zip(x,a)),sum(i<j for i,j in zip(x,a)))
if "-v" in sys.argv:
    for r in G: print({v:round(rr(f(r),r["gold"]),2) for v,f in V.items()},set(r["gold"])&set(r["pool"])!=set(),r["q"][:80])
