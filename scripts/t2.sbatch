#!/bin/bash
#SBATCH -J spark-t2
#SBATCH -p coc-gpu
#SBATCH --gres=gpu:1
#SBATCH --constraint="gpu-l40s|gpu-a100|gpu-a40"
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH -t 2:00:00
#SBATCH -o spark-t2-%j.log
module load ollama anaconda3/2023.03 >/dev/null 2>&1
PORT=$((20000 + SLURM_JOB_ID % 20000)); export OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_MODELS=$HOME/scratch/ollama-models OLLAMA_KEEP_ALIVE=1h
ollama serve > $HOME/scratch/spark/ollama-$SLURM_JOB_ID.log 2>&1 & for i in $(seq 60); do curl -s $OLLAMA_HOST >/dev/null && break; sleep 2; done
D=~/scratch/spark; . $D/venv/bin/activate
S=$D/docs/PM_PMC_Task2_Sample_Submission.jsonl
# the three frozen runs (same settings as run.sh RUN=1|2|3) on the 6 official samples
while read -r r opt; do
  O=$D/dev_t2_r$r.jsonl; rm -f $O $D/trace_t2_r$r.jsonl  # t2.py resumes an existing file
  echo "== t2 run $r: $opt"; SECONDS=0
  python $D/t2.py --ollama http://$OLLAMA_HOST $opt --run northmooring-t2-r$r --trace $D/trace_t2_r$r.jsonl $D/idx $D/pmc_idx $S $O --gold $S </dev/null
  echo "run $r seconds $SECONDS"; python $D/validate_t2.py $O $D/pmc_idx $D/idx </dev/null
done <<R
1 --support contradicted --k 14
2 --support strict --k 14
3 --support contradicted --k 24
R
kill %1
