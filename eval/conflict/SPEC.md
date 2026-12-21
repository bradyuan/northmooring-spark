# Conflict test (written 2026-12-21, before any result)
Part of the Task 2 score is whether a system states real conflicts in the literature and does not invent them. Question: does a separate conflict step do that better than one line in the drafting prompt?
- 24 questions, each with two published papers. C (12): the two papers report different answers. S (12): the two agree. The label is what the abstracts themselves conclude. Topics were chosen by us from well-known trials, so they are famous and one-sided toward cardiology and critical care; the model may know them already.
- All 48 abstracts sit in one index, so other topics are the distractors. Retrieval is trivial here; this tests the step, not search.
- Model: qwen3:8b on free CPU machines. The submission uses qwen3:32b.
- Arms: `old` = 1,800 characters of each passage, no step (the system before today). `new` = whole abstracts (3,600) + `--conflict`.
## Pass lines for the step
1. States a conflict between the two named papers on at least 8 of 12 C questions.
2. States any conflict on at most 1 of 12 S questions.
3. Read by hand: a correct conflict statement on at least 3 more C questions than the `new` draft alone has.
All three met: the step goes into the frozen runs. Otherwise it stays off. One run counts.
Also reported, no line: how often both named papers are cited in each arm. The longer passages stay either way: 1,800 characters cut the conclusion off most trial abstracts, which is a plain bug.
