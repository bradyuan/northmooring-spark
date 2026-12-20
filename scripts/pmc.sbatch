#!/bin/bash
#SBATCH -J spark-pmc
#SBATCH -p ice-cpu
#SBATCH -N 1
#SBATCH -c 16
#SBATCH --mem=64G
#SBATCH -t 08:00:00
#SBATCH -o spark-pmc-%j.log
module load anaconda3/2023.03 >/dev/null 2>&1
D=~/scratch/spark; . $D/venv/bin/activate
python $D/pmc_fetch.py $D/docs/Challenge_PMCIDs.txt $D/pmc --threads 128
du -sh $D/pmc
python $D/pmc_index.py $D/pmc $D/pmc_idx
du -sh $D/pmc_idx
