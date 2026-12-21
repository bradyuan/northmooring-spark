# North Mooring · SPARK PubMed/PMC system

Entry by North Mooring (Grasstree LLC) to the NLM SPARK 2027 PubMed/PMC challenges, Task 1 (known-item retrieval) and Task 2 (open-ended synthesis with citations).

**Design principle: the model proposes, a deterministic check disposes.** An open-weight LLM is used only for recall and drafting. Every identifier and every quoted excerpt the system emits is verified against the local NLM corpus by plain code before it leaves the system. Nothing ungrounded is ever returned.

## Architecture

```
                 ┌──────────── offline build (scripts/) ────────────┐
 NLM .pubmed-spark (1,306 files, md5-verified) → parse_pubmed.py → jsonl → build_index.py → BM25 index (39.2M records)
 PMC OA (Challenge_PMCIDs, S3 daily inventory) → pmc_fetch.py   → jsonl.gz → pmc_index.py → passage BM25 index
                 └───────────────────────────────────────────────────┘

 Task 1  question → Qwen3-32B: candidate citations {title, first author, year} + 6 keyword queries
                    (incl. the vocabulary the original authors used at the time)
                  → BM25 over title/abstract/MeSH, round-robin pool ≤ 80 records
                  → TITLE-TWIN COLLAPSE: records sharing a title (follow-up letters reuse it) resolve
                    to the earliest primary record
                  → Qwen3-32B reranks REAL records only (title, year, journal, type, abstract start)
                  → top 5 PMIDs; every ID emitted exists in the snapshot (no generated identifiers)

 Task 2  question → Qwen3-32B search queries → BM25 over PMC passages + PubMed abstracts (k = 14)
                  → Qwen3-32B drafts sentences, each citing passages with a quoted excerpt
                  → GROUNDING GATE: excerpt must be a verbatim substring of the cited passage
                    (or is snapped to the source sentence it paraphrases at similarity ≥ 0.75), else dropped;
                    a sentence with no surviving citation is dropped
                  → validate_t2.py (official schema)
```

## Requirements met
- Open-weight model only (Qwen3-32B, Apache-2.0), served locally by Ollama. Zero network egress at run time.
- All sources are public NLM releases: the challenge PubMed snapshot and the PMC Open Access subset restricted to `Challenge_PMCIDs.txt`.
- Deterministic, temperature 0; reruns reproduce the submitted responses.

## Dev results
**Task 1, 2026-12-20:** 33 dev questions (the 6 official samples + 27 written by us, gold PMIDs resolved from exact titles), top-5 output: **MRR 0.727**, 24/33 gold at rank 1.
Two limits on that number:
- It is a development score, not a held-out one: prompts and pooling were revised against these same questions.
- It was measured on the version before title-twin collapse. The current `src/t1.py` has not been re-scored yet.

**Task 2:** the official sample file passes `validate_t2.py` 6/6, which checks the validator and schema. The Task 2 pipeline itself has no end-to-end score yet.

## Citation counts (experimental, off by default)
Most Task 1 misses were landmark papers outranked by a follow-up or a republished twin. The snapshot's own reference lists hold a signal for that: `src/refs_indegree.py` counts how many snapshot records cite each PMID, with no outside data. On one snapshot file its 655,347 citation pairs match a full XML parse exactly.

We tested the idea on 36 new questions, with the four variants fixed before scoring. This was a **proxy, not this system**: PubMed's web search instead of our BM25 index, Qwen3-8B instead of Qwen3-32B, and NIH iCite counts instead of in-corpus counts. Gold was resolvable for 33 questions and was in the candidate pool for 24.

| ranking | MRR (33) | better / worse than model only |
|---|---|---|
| model only | 0.540 | |
| model, citation counts shown in the prompt | 0.606 | 3 / 0 |
| model order fused with citation order | 0.621 | 6 / 0 |
| citation order only | 0.697 | 6 / 1 |

Citation order alone scores best here because our questions all target very famous papers. It is not safe on the real task: for the official AlphaFold sample the expected paper (31116374) has 187 citations and its better-known successor (34265844) has 32,634. So citations are used only as a fused signal, and stay off until `scripts/t1_cites.sbatch` scores them in the full system. One rule changed mid-run: after the first three questions' output showed that letters reuse a trial's title, gold was restricted to the primary paper, using record type and never citations. All four variants are reported. Questions, code and raw runs: `eval/citation-proxy/`.

## Reproduce
1. Build the corpora and indexes (Slurm scripts in `scripts/`, CPU nodes): `fetch.sbatch` → `index.sbatch` → `pmc.sbatch`. Output: `/data/idx` (PubMed) and `/data/pmcidx` (PMC passages).
2. Build the image: `docker build -t northmooring-spark .`
3. Run: `docker run --gpus all -v /path/to/data:/data northmooring-spark t1 questions.jsonl t1_out.jsonl` (or `t2 ...`). Add `-e CITES=1` to use `/data/cites.npy`, built by `scripts/refs.sbatch`. One 48 GB GPU (L40S / A40 / A100) is enough.

## Files
| path | role |
|---|---|
| `src/parse_pubmed.py` | PubMed XML → jsonl (pmid, title, abstract, year, authors, journal, MeSH, publication types) |
| `src/build_index.py` | tantivy BM25 index over the PubMed jsonl |
| `src/pmc_fetch.py`, `src/pmc_index.py` | PMC OA paragraphs for the challenge PMCIDs → passage index |
| `src/refs_indegree.py` | in-corpus citation counts from the snapshot's reference lists |
| `src/t1.py` | Task 1 pipeline + MRR on a dev set |
| `src/t2.py`, `src/validate_t2.py` | Task 2 pipeline + grounding gate + schema check |
| `Dockerfile`, `run.sh` | packaged runtime |

## Use of AI coding tools
Built with AI coding assistants as tools (permitted by FAQ A4.2); the system design, the deterministic verification layer and all runs are the participant's own.

License: MIT · © 2026 Grasstree LLC (North Mooring) · northmooring.com
