#!/bin/bash
#SBATCH -J spark-t1c
#SBATCH -p coc-gpu
#SBATCH --gres=gpu:1
#SBATCH --constraint="gpu-l40s|gpu-a100|gpu-a40"
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH -t 4:00:00
#SBATCH -o spark-t1c-%j.log
# current t1.py: no citations vs prompt vs fuse, on the 33 dev questions and the 36 new ones (heldout_t1.jsonl)
module load ollama anaconda3/2023.03 >/dev/null 2>&1
PORT=$((20000 + SLURM_JOB_ID % 20000)); export OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_MODELS=$HOME/scratch/ollama-models OLLAMA_KEEP_ALIVE=1h
D=~/scratch/spark; . $D/venv/bin/activate
ollama serve > $D/ollama-$SLURM_JOB_ID.log 2>&1 & for i in $(seq 60); do curl -s $OLLAMA_HOST >/dev/null && break; sleep 2; done
for s in heldout_t1 dev_t1; do
  rm -f $D/${s}_none.jsonl $D/${s}_prompt.jsonl $D/${s}_fuse.jsonl  # t1.py resumes an existing file; a scoring run starts clean
  echo "== $s none";   python $D/t1.py --ollama http://$OLLAMA_HOST $D/idx $D/$s.jsonl $D/${s}_none.jsonl
  for m in prompt fuse; do echo "== $s $m"; python $D/t1.py --ollama http://$OLLAMA_HOST --cites $D/cites.npy --cite-mode $m $D/idx $D/$s.jsonl $D/${s}_$m.jsonl; done
done
kill %1
