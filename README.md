# North Mooring · SPARK PubMed/PMC system

Entry by North Mooring (Grasstree LLC) to the NLM SPARK 2027 PubMed/PMC challenges, Task 1 (known-item retrieval) and Task 2 (open-ended synthesis with citations).

**Design principle: the model proposes, a deterministic check disposes.** An open-weight LLM is used only for recall and drafting. Every identifier and every quoted excerpt the system emits is checked against the local NLM corpus by plain code before it leaves the system. Whether a sentence is *supported* by its excerpt is a harder question: that check is a filter with a measured error rate (see Claim gate), not a guarantee.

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
                  → each passage shown to the model up to 3,600 characters
                  → Qwen3-32B drafts sentences, each citing passages with a quoted excerpt
                  → GROUNDING GATE: excerpt must be a verbatim substring of the cited passage
                    (or is snapped to the source sentence it paraphrases at similarity ≥ 0.75), else dropped;
                    a sentence with no surviving citation is dropped
                  → CLAIM GATE (src/gate.py): plain code drops a sentence whose numbers are missing from its excerpts
                    or whose direction (increase / decrease) is opposite; then Qwen3-32B re-reads sentence + excerpts
                    alone and contradicted sentences are dropped
                  → nothing left: two redrafts with fixed seeds, then one quoted source sentence as a last resort
                  → validate_t2.py (official schema)
```

## Requirements met
- Open-weight model only (Qwen3-32B, Apache-2.0), served locally by Ollama. Zero network egress at run time.
- All sources are public NLM releases: the challenge PubMed snapshot and the PMC Open Access subset restricted to `Challenge_PMCIDs.txt`.
- Temperature 0 (redrafts use 0.4 with a fixed seed), so reruns are meant to reproduce the responses. Not yet verified across machines.

## Dev results
**Task 1, 2026-12-20:** 33 dev questions (the 6 official samples + 27 written by us, gold PMIDs resolved from exact titles), top-5 output: **MRR 0.727**, 24/33 gold at rank 1.
Two limits on that number:
- It is a development score, not a held-out one: prompts and pooling were revised against these same questions.
- It was measured on the version before title-twin collapse. That later version had a bug that stopped it on the first question (a name reused for two things). It was fixed on 2026-12-21 and has not been re-scored yet.

**Task 2:** the official sample file passes `validate_t2.py` 6/6, which checks the validator and schema. The Task 2 pipeline itself has no answer-quality score yet.

## Claim gate (Task 2)
Tested on [SciFact](https://github.com/allenai/scifact): biomedical claims labelled by experts against paper abstracts. The code rules were adjusted on the training split and frozen; the numbers below are a random 180 pairs from the dev split. Model read here = Qwen3-8B, not the 32B the system runs.

| gate | supported claims wrongly dropped | contradicted claims dropped | no-evidence claims dropped |
|---|---|---|---|
| code rules only | 5/74 = 7% (3%-15%) | 7/42 = 17% (8%-31%) | 9/64 = 14% (8%-25%) |
| model read, drop contradicted only | 1/74 = 1% (0%-7%) | 24/42 = 57% (42%-71%) | 2/64 = 3% (1%-11%) |
| code + drop contradicted (default) | 5/74 = 7% (3%-15%) | 27/42 = 64% (49%-77%) | 11/64 = 17% (10%-28%) |
| code + drop everything not supported (strict) | 20/74 = 27% (18%-38%) | 38/42 = 90% (78%-96%) | 62/64 = 97% (89%-99%) |

Brackets are 95% intervals.

The code rules are weak alone; most of the work is done by the model read. `--support strict` removes nearly all unsupported claims but costs about a quarter of the good ones. The default stays lenient until both are compared on the official sample questions.

SciFact claims were written by people, some deliberately false. Sentences drafted by a model from the passages will fail in other ways, so read this as a check of the gate, not a forecast of the Task 2 score. Code and per-pair verdicts: `eval/claim-gate/`.

## Conflict step (Task 2, off by default)
`--conflict` adds one separate model call that looks for two papers giving opposing answers. Plain code then checks that both quotes exist, come from different papers and cover every number in the sentence, and a second model read that sees only the two quotes must agree they are opposed. It is not in any of the three runs yet: the test in `eval/conflict/` (24 questions, pass lines fixed before the run) decides.

Building that test exposed a bug, fixed on 2026-12-21: passages were cut at 1,800 characters, and 43 of the 48 trial abstracts in the test are longer than that. Structured abstracts put the conclusion last, so the model often never saw it. Task 2 results from before the fix were produced with the cut in place.

## Robustness tests
`eval/claim-gate/e2e.py` runs both pipelines on small real indexes with a stub model that sends good, false and malformed replies on purpose. Both now finish 5 of 5 questions; before 2026-12-21 Task 1 finished 0 and Task 2 finished 1. This tests the code path, not answer quality. The container itself is tested separately (see Deployment).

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
2. Build the image, in one of two forms:
   - `docker build -t northmooring-spark .` bakes the weights in (about 20 GB more). Nothing else to supply but the indexes.
   - `docker build --target runtime -t northmooring-spark:runtime .` leaves them out. Mount a folder holding the Ollama model store at `/root/.ollama`, for example one synced from S3.
3. Run, with the network off:
   `docker run --rm --gpus all --network none -v /path/to/data:/data northmooring-spark t1 questions.jsonl t1_out.jsonl` (or `t2 ...`). File names are relative to `/data`. `cites.npy`, built by `scripts/refs.sbatch`, goes in the same folder.

### The three runs per task
Each task accepts up to three runs, scored independently. All of ours come from this one image and one set of artifacts; `-e RUN=2` or `-e RUN=3` picks one (default 1). The settings are written in `run.sh`, so they freeze with it, and each output record carries its run id. A file holding one run is never continued by another.

| run id | task | setting |
|---|---|---|
| `northmooring-t1-r1` | 1 | model ranking only |
| `northmooring-t1-r2` | 1 | model order fused with in-corpus citation order (needs `cites.npy`) |
| `northmooring-t1-r3` | 1 | citation counts shown to the model (needs `cites.npy`) |
| `northmooring-t2-r1` | 2 | 14 passages; contradicted sentences dropped |
| `northmooring-t2-r2` | 2 | 14 passages; every sentence not judged supported dropped (strict) |
| `northmooring-t2-r3` | 2 | 24 passages; contradicted sentences dropped |

None of the six has been scored on the full system in this form yet, so the settings may still change before the 2027-01-15 freeze.

`/data` holds `idx/` (PubMed index), `pmcidx/` (PMC passage index) and the question files.

## Deployment
| item | value |
|---|---|
| CPU architecture | x86_64 |
| GPU | one NVIDIA card with 48 GB (L40S, A40 or A100). No multi-GPU or multi-node setup |
| AWS equivalent | g6e.2xlarge (one L40S, 8 vCPU, 64 GB RAM). Not yet run there |
| topology | one container: Ollama and the Python pipeline, talking over 127.0.0.1 only |
| base image | `ollama/ollama:0.12.6`, pinned by digest |
| model | `qwen3:32b` (Qwen3-32B, Q4_K_M, Apache-2.0), manifest sha256 `030ee887880f...`, checked at every start |
| Python packages | `tantivy==0.26.2`, `numpy==2.3.5` |
| inference | temperature 0; context 16,384 tokens (Task 1), 32,768 (Task 2) |

Checks built into the image:
- `verify` recomputes the sha256 of every weight file.
- `manifest` prints the sha256 of every index and code file, for the upload package.
- An interrupted run resumes: rerun the same command and finished questions are kept.
- A missing or different model, a missing question file or a failed model load stops the run with a non-zero exit code. Without this, the pipelines would fall back to plain keyword search and write answers that look normal.

### Container test
`.github/workflows/container.yml` runs on every change to the image or the code: on a clean x86_64 machine it
1. builds the weights-free image, then uses the repo's own scripts inside it to parse and index one real snapshot file (`pubmed27n0900`, 30,000 records);
2. checks that a missing model, a wrong model, a missing question file, an unknown run, a citation run without its citation file and a bad command each stop with an error and write nothing;
3. runs Task 1 and Task 2 with `--network none` and a small real model (Qwen3-0.6B, a stand-in), then checks both outputs and that an interrupted Task 1 run resumes;
4. builds the full image with the 32B weights and recomputes their sha256 with the network off.

The passage index in this test holds abstracts, standing in for PMC full text.

What it does not show: nothing here ran on a GPU, on the full 39.2M-record index, or with the 32B model answering questions. It tests the packaging, not the score.

## Files
| path | role |
|---|---|
| `src/parse_pubmed.py` | PubMed XML → jsonl (pmid, title, abstract, year, authors, journal, MeSH, publication types) |
| `src/build_index.py` | tantivy BM25 index over the PubMed jsonl |
| `src/pmc_fetch.py`, `src/pmc_index.py` | PMC OA paragraphs for the challenge PMCIDs → passage index |
| `src/refs_indegree.py` | in-corpus citation counts from the snapshot's reference lists |
| `src/t1.py` | Task 1 pipeline + MRR on a dev set |
| `src/t2.py`, `src/validate_t2.py` | Task 2 pipeline + schema check |
| `src/gate.py` | Task 2 excerpt gate and claim gate (pure functions) |
| `Dockerfile`, `run.sh` | packaged runtime |
| `eval/t2-proxy/`, `.github/workflows/t2-proxy.yml` | Task 2 test on a small real corpus with Qwen3-8B; plan and pass lines in `SPEC.md`, fixed before the run |
| `eval/conflict/`, `.github/workflows/conflict.yml` | conflict test: 12 pairs of trials that disagree, 12 that agree |
| `eval/container/`, `.github/workflows/container.yml` | container test |

## Use of AI coding tools
Built with AI coding assistants as tools (permitted by FAQ A4.2); the system design, the deterministic verification layer and all runs are the participant's own.

License: MIT · © 2026 Grasstree LLC (North Mooring) · northmooring.com
