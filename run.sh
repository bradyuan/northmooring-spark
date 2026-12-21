#!/bin/bash
# usage: docker run --gpus all --network none -v /path/to/data:/data image CMD
#   t1|t2 questions.jsonl out.jsonl   answer questions (paths relative to /data)
#   verify                            check the model weights against their sha256 digests
#   manifest                          sha256 of every index file under /data and of the code, for the upload package
# Every failure stops with a non-zero exit: without the model the pipelines would still write plausible keyword-search answers.
set -euo pipefail
MODEL=${MODEL:-qwen3:32b}; M=${OLLAMA_MODELS:-/root/.ollama/models}
MF="$M/manifests/registry.ollama.ai/library/${MODEL/://}"
model_id() {
  [ -f "$MF" ] || { echo "FATAL: model $MODEL is not in $M (bake it in, or mount the weights at /root/.ollama)" >&2; exit 3; }
  got=$(sha256sum "$MF" | cut -d' ' -f1)
  [ -z "${MODEL_ID:-}" ] || [ "$got" = "$MODEL_ID" ] || { echo "FATAL: $MODEL manifest is $got, expected $MODEL_ID" >&2; exit 3; }
}
case "${1:-}" in
  verify) model_id
    grep -o 'sha256:[0-9a-f]\{64\}' "$MF" | sort -u | while IFS=: read -r _ h; do echo "$h  $M/blobs/sha256-$h"; done | sha256sum -c - ; exit ;;
  manifest) (cd /data && find . -type f \( -path './idx/*' -o -path './pmcidx/*' -o -name cites.npy \) ! -name '*.lock' -print0 | sort -z | xargs -0 -r sha256sum)
    (cd /spark && find . -type f ! -name '*.pyc' -print0 | sort -z | xargs -0 sha256sum); exit ;;
  t1|t2) [ $# -eq 3 ] || { echo "usage: $1 questions.jsonl out.jsonl" >&2; exit 2; } ;;
  *) echo "usage: t1|t2 questions.jsonl out.jsonl | verify | manifest" >&2; exit 2 ;;
esac
model_id
[ -f "/data/$2" ] || { echo "FATAL: /data/$2 not found" >&2; exit 3; }
ollama serve >/tmp/ollama.log 2>&1 &
for i in $(seq 60); do ollama list >/dev/null 2>&1 && break; sleep 1; done
# Load the model once with a long limit, so a slow or failed load is caught here and not inside question 1.
python3 - "$MODEL" <<'P' || { tail -20 /tmp/ollama.log >&2; echo "FATAL: $MODEL did not load" >&2; exit 4; }
import json, sys, urllib.request as u
b = json.dumps({"model": sys.argv[1], "prompt": "Reply with OK. /no_think", "stream": False, "options": {"num_predict": 8}}).encode()
r = json.loads(u.urlopen(u.Request("http://127.0.0.1:11434/api/generate", b, {"Content-Type": "application/json"}), timeout=1800).read())
assert r.get("done"), r
print("model loaded in %.0f s" % (r.get("load_duration", 0) / 1e9), file=sys.stderr)
P
if [ "$1" = t1 ]; then
  C=(); [ "${CITES:-0}" = 1 ] && C=(--cites /data/cites.npy)
  python3 /spark/src/t1.py ${C[@]+"${C[@]}"} --model "$MODEL" /data/idx "/data/$2" "/data/$3"
else
  python3 /spark/src/t2.py --model "$MODEL" /data/idx /data/pmcidx "/data/$2" "/data/$3"
  python3 /spark/src/validate_t2.py "/data/$3" /data/pmcidx /data/idx
fi
