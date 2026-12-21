"""Task 2 gates. Pure functions, no index and no network, so they can be tested anywhere.
1. excerpt gate (snap): a quoted excerpt must exist in the cited passage.
2. claim gate (claim_conflicts): plain-code check that a claim does not clash with its own excerpts
   (numbers missing from the evidence, opposite direction).
3. support gate (support_prompt / read_support): the same open-weight model re-reads claim + excerpts alone.
4. conflict gate (clean_conflict, opposed_prompt / read_opposed): a stated conflict needs two real quotes from two papers and a second read.
Gates 2 to 4 are filters, not proof: see eval/claim-gate/ for measured error rates."""
import difflib, json, re
ws = lambda s: re.sub(r"\s+", " ", s if isinstance(s, str) else "").strip()

def snap(ex, text):
    """verbatim -> keep; else the source sentence it paraphrases (>= 0.75) -> that sentence; else None."""
    e, t = ws(ex), ws(text)
    if len(e) < 20: return None
    if e in t: return e
    best = (0, None)
    for s in re.split(r"(?<=[.!?])\s+", t):
        r = difflib.SequenceMatcher(None, e.lower(), s.lower(), autojunk=False).ratio()
        if r > best[0]: best = (r, s)
    return best[1] if best[0] >= 0.75 and len(best[1]) >= 20 else None

def salvage(raw):
    """A draft whose JSON broke off (length cap, one bad comma) -> the sentence objects that are complete; [] if none."""
    raw = raw if isinstance(raw, str) else ""; dec, out, i = json.JSONDecoder(), [], raw.find('"sentences"')
    i = raw.find("{", i) if i >= 0 else -1
    while i >= 0:
        try: o, j = dec.raw_decode(raw, i)
        except ValueError: o, j = None, i + 1
        if isinstance(o, dict) and isinstance(o.get("text"), str) and isinstance(o.get("cites"), list): out.append(o)
        i = raw.find("{", j)
    return {"sentences": out}

def clean_draft(d):
    """Model JSON -> [(text, [(passage number, excerpt)])]. Any malformed part is skipped, never raised."""
    if isinstance(d, dict): d = d.get("sentences")
    out = []
    for s in d if isinstance(d, list) else []:
        if not isinstance(s, dict) or not isinstance(s.get("text"), str): continue
        t = ws(re.sub(r"\[\s*P?\d+(\s*,\s*P?\d+)*\s*\]", "", s["text"]))
        cites = []
        for c in s["cites"] if isinstance(s.get("cites"), list) else []:
            if not isinstance(c, dict) or not isinstance(c.get("excerpt"), str): continue
            m = re.fullmatch(r"\[?P?(\d+)\]?", str(c.get("p", "")).strip())
            if m: cites.append((int(m.group(1)), c["excerpt"]))
        if t: out.append((t, cites))
    return out

# numbers that stand alone: not part of a name such as CD8, IL-6, COVID-19 or p53
NUM = re.compile(r"(?<![\w.\-/])(\d[\d,]*(?:\.\d+)?)(?![\w/]|-[A-Za-z]|\.\d)")
def numbers(s): return {n.replace(",", "").rstrip(".") for n in NUM.findall(s)}
UP = re.compile(r"\b(increas\w*|elevat\w*|higher|rais(?:e|es|ed|ing)|enhanc\w*|promot\w*|upregulat\w*|up-regulat\w*|activat(?:e|es|ed|ing)|induc(?:e|es|ed|ing)|greater|accelerat\w*|improv\w*|stimulat\w*)\b", re.I)
DOWN = re.compile(r"\b(decreas\w*|reduc\w*|lower\w*|inhibit\w*|suppress\w*|downregulat\w*|down-regulat\w*|impair\w*|diminish\w*|attenuat\w*|prevent\w*|block(?:s|ed|ing)?|declin\w*|fewer|imped\w*|abolish\w*)\b", re.I)
NEG = re.compile(r"\b(not|no|without|neither|nor|cannot|fail(?:s|ed)?|unaffected|unchanged|unrelated|lacks?|absence)\b", re.I)
def claim_conflicts(claim, excerpts):
    """-> list of reasons; empty = no conflict found (which is not the same as supported)."""
    e = " ".join(excerpts); out = []
    miss = numbers(claim) - numbers(e)
    if miss: out.append("number not in evidence: " + ", ".join(sorted(miss)))
    cu, cd, eu, ed = (bool(r.search(x)) for x, r in ((claim, UP), (claim, DOWN), (e, UP), (e, DOWN)))
    cn, en = bool(NEG.search(claim)), bool(NEG.search(e))
    if cn == en and ((cu and not cd and ed and not eu) or (cd and not cu and eu and not ed)): out.append("opposite direction")
    return out

def support_prompt(claim, excerpts):
    return ("Evidence excerpts from published papers:\n" + "\n".join("- " + ws(x) for x in excerpts) + f"\n\nClaim: {claim}\n\n"
            "Using ONLY the excerpts, does the evidence support the claim? Check direction (increase or decrease), negation, numbers, "
            "population and the exact entities. SUPPORTED = the excerpts state or directly imply the whole claim. CONTRADICTED = they say "
            'the opposite. NOT_ENOUGH = anything else. JSON {"verdict":"SUPPORTED|CONTRADICTED|NOT_ENOUGH"}')
def read_support(d):
    v = d.get("verdict") if isinstance(d, dict) else None
    return v if v in ("SUPPORTED", "CONTRADICTED", "NOT_ENOUGH") else "NOT_ENOUGH"

def clean_conflict(d, ps):
    """Model JSON -> ((sentence, [(passage, excerpt), (passage, excerpt)]), "") or (None, reason). Never raises."""
    if not isinstance(d, dict) or d.get("conflict") is not True: return None, "none reported"
    t = ws(re.sub(r"\[\s*P?\d+(\s*,\s*P?\d+)*\s*\]", "", d["sentence"])) if isinstance(d.get("sentence"), str) else ""
    if len(t) < 20: return None, "no sentence"
    ev = []
    for k in "ab":
        c = d.get(k) if isinstance(d.get(k), dict) else {}
        m = re.fullmatch(r"\[?P?(\d+)\]?", str(c.get("p", "")).strip()); n = int(m.group(1)) if m else 0
        if not 1 <= n <= len(ps): return None, "no such passage"
        ex = snap(c.get("excerpt"), ps[n - 1]["text"])
        if not ex: return None, "quote not found"
        ev.append((ps[n - 1], ex))
    if len({p["pmid"] or p["pmcid"] for p, _ in ev}) < 2: return None, "same paper"
    if numbers(t) - numbers(" ".join(e for _, e in ev)): return None, "number not in evidence"
    return (t, ev), ""
def opposed_prompt(q, ex):
    return (f"Question: {q}\n\nFinding A: {ws(ex[0])}\nFinding B: {ws(ex[1])}\n\nDo findings A and B give opposing answers to the question? "
            "OPPOSED = one answers yes and the other answers no, no difference, or harm. AGREE = both point the same way. "
            'UNRELATED = at least one does not answer the question. JSON {"verdict":"OPPOSED|AGREE|UNRELATED"}')
def read_opposed(d):
    v = d.get("verdict") if isinstance(d, dict) else None
    return v if v in ("OPPOSED", "AGREE", "UNRELATED") else "UNREADABLE"
