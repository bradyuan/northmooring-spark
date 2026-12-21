#!/bin/bash
#SBATCH -J spark-refs
#SBATCH -p ice-cpu
#SBATCH -N 1
#SBATCH -c 12
#SBATCH --mem=64G
#SBATCH -t 08:00:00
#SBATCH -o spark-refs-%j.log
# in-corpus citation counts: streams the snapshot again (raw xml was not kept), writes ~1,306 small files + one array
module load anaconda3/2023.03 >/dev/null 2>&1
D=~/scratch/spark; . $D/venv/bin/activate; cd $D
python -c "import numpy" || pip install -q numpy
xargs -P 10 -n 4 python $D/refs_indegree.py map $D/refs < $D/files.txt >> refs.log 2>&1
n=$(ls $D/refs/*.npz | grep -vc tmp); echo "files: $n of $(wc -l < files.txt)"
[ "$n" -eq "$(wc -l < files.txt)" ] && python $D/refs_indegree.py merge $D/refs $D/cites.npy
