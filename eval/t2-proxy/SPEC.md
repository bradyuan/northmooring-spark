# Task 2 test on a small real corpus (written 2026-12-21, before any result)
Question: with a realistic model, does the Task 2 pipeline give real cited answers, or does it fall back to one quoted sentence as it did with the 0.6B stand-in?
- 12 questions: the 6 official sample questions + 6 of ours. Corpus: PubMed search results for hand-written topic queries, all questions pooled, plus some open PMC full texts (`corpus.py`).
- Model: qwen3:8b on GitHub's free CPU runners. The submission uses qwen3:32b, so this is not its score.
- Retrieval is easier than on the full 39M-record index. No official metric is computed (the grader is not public to us).
- Corpus dry run (no model): 2,646 records, 308 full texts; 7 of the 12 sample references are in it, so at most 7 can be cited.
## Pass lines
1. 12 of 12 records valid (`src/validate_t2.py`).
2. The quoted-sentence fallback is used on at most 1 of 12.
3. At least 3 kept sentences on at least 10 of 12.
4. Of the kept sentences, at most 10% are not supported by their own excerpt (read by hand; one reader, an AI).
Also reported, no line: salvaged replies, drops by reason, what `--support strict` would have dropped, how many sample-answer references were cited. One run counts. All lines are reported, met or not.
