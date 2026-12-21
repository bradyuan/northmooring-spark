#!/bin/bash
# usage: docker run --gpus all -v /path/to/data:/data image t1|t2 questions.jsonl out.jsonl
set -e
ollama serve >/dev/null 2>&1 &
for i in $(seq 60); do ollama list >/dev/null 2>&1 && break; sleep 1; done
case "$1" in
  t1) C=(); [ "$CITES" = 1 ] && C=(--cites /data/cites.npy)
      python3 /spark/src/t1.py "${C[@]}" /data/idx "/data/$2" "/data/$3" ;;
  t2) python3 /spark/src/t2.py /data/idx /data/pmcidx "/data/$2" "/data/$3" && python3 /spark/src/validate_t2.py "/data/$3" ;;
  *) echo "usage: t1|t2 questions.jsonl out.jsonl"; exit 2 ;;
esac
