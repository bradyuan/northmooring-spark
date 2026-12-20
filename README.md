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

## Dev results (2026-12-20)
Task 1, 33 dev questions (the 6 official samples + 27 held-out known-item questions with resolved gold PMIDs), top-5 output: **MRR 0.727**; 24/33 gold at rank 1. Every emitted PMID exists in the snapshot (0 generated identifiers).
Task 2: the official sample passes `validate_t2.py` 6/6; every surviving excerpt is a verbatim substring of its cited passage.

## Reproduce
1. Build the corpora and indexes (Slurm scripts in `scripts/`, CPU nodes): `fetch.sbatch` → `index.sbatch` → `pmc.sbatch`. Output: `/data/idx` (PubMed) and `/data/pmcidx` (PMC passages).
2. Build the image: `docker build -t northmooring-spark .`
3. Run: `docker run --gpus all -v /path/to/data:/data northmooring-spark t1 questions.jsonl t1_out.jsonl` (or `t2 ...`). One 48 GB GPU (L40S / A40 / A100) is enough.

## Files
| path | role |
|---|---|
| `src/parse_pubmed.py` | PubMed XML → jsonl (pmid, title, abstract, year, authors, journal, MeSH, publication types) |
| `src/build_index.py` | tantivy BM25 index over the PubMed jsonl |
| `src/pmc_fetch.py`, `src/pmc_index.py` | PMC OA paragraphs for the challenge PMCIDs → passage index |
| `src/t1.py` | Task 1 pipeline + MRR on a dev set |
| `src/t2.py`, `src/validate_t2.py` | Task 2 pipeline + grounding gate + schema check |
| `Dockerfile`, `run.sh` | packaged runtime |

## Use of AI coding tools
Built with AI coding assistants as tools (permitted by FAQ A4.2); the system design, the deterministic verification layer and all runs are the participant's own.

License: MIT · © 2026 Grasstree LLC (North Mooring) · northmooring.com
