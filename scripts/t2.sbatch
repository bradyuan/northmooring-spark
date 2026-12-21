#!/bin/bash
#SBATCH -J spark-t2
#SBATCH -p coc-gpu
#SBATCH --gres=gpu:1
#SBATCH --constraint="gpu-l40s|gpu-a100|gpu-a40"
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH -t 1:00:00
#SBATCH -o spark-t2-%j.log
module load ollama anaconda3/2023.03 >/dev/null 2>&1
PORT=$((20000 + SLURM_JOB_ID % 20000)); export OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_MODELS=$HOME/scratch/ollama-models OLLAMA_KEEP_ALIVE=1h
ollama serve > $HOME/scratch/spark/ollama-$SLURM_JOB_ID.log 2>&1 & for i in $(seq 60); do curl -s $OLLAMA_HOST >/dev/null && break; sleep 2; done
D=~/scratch/spark; . $D/venv/bin/activate
S=$D/docs/PM_PMC_Task2_Sample_Submission.jsonl
rm -f $D/dev_t2_run.jsonl  # t2.py resumes an existing file
python $D/t2.py --ollama http://$OLLAMA_HOST $D/idx $D/pmc_idx $S $D/dev_t2_run.jsonl --gold $S
python $D/validate_t2.py $D/dev_t2_run.jsonl $D/pmc_idx $D/idx
kill %1
