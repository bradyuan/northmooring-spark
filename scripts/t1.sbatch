#!/bin/bash
#SBATCH -J spark-t1
#SBATCH -p coc-gpu
#SBATCH --gres=gpu:1
#SBATCH --constraint="gpu-l40s|gpu-a100|gpu-a40"
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH -t 1:00:00
#SBATCH -o spark-t1-%j.log
module load ollama anaconda3/2023.03 >/dev/null 2>&1
PORT=$((20000 + SLURM_JOB_ID % 20000)); export OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_MODELS=$HOME/scratch/ollama-models OLLAMA_KEEP_ALIVE=1h
ollama serve > $HOME/scratch/spark/ollama-$SLURM_JOB_ID.log 2>&1 & for i in $(seq 60); do curl -s $OLLAMA_HOST >/dev/null && break; sleep 2; done
D=~/scratch/spark; . $D/venv/bin/activate
python $D/t1.py $D/idx $D/dev_t1.jsonl --resolve
rm -f $D/dev_t1_run.jsonl  # t1.py resumes an existing file
python $D/t1.py --ollama http://$OLLAMA_HOST $D/idx $D/dev_t1.jsonl $D/dev_t1_run.jsonl
kill %1
