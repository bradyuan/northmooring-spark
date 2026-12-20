#!/bin/bash
#SBATCH -J spark-index
#SBATCH -p ice-cpu
#SBATCH -N 1
#SBATCH -c 16
#SBATCH --mem=64G
#SBATCH -t 08:00:00
#SBATCH -o spark-index-%j.log
module load anaconda3/2023.03 >/dev/null 2>&1
D=~/scratch/spark; . $D/venv/bin/activate
python $D/build_index.py $D/jsonl $D/idx
du -sh $D/idx
