#!/bin/bash
#SBATCH -J spark-fetch
#SBATCH -p ice-cpu
#SBATCH -N 1
#SBATCH -c 16
#SBATCH --mem=48G
#SBATCH -t 08:00:00
#SBATCH -o spark-fetch-%j.log
D=~/scratch/spark; mkdir -p $D/raw $D/jsonl; cd $D
curl -s https://ftp.ncbi.nlm.nih.gov/pubmed/.pubmed-spark/ | grep -o 'pubmed[0-9a-z]*\.xml\.gz"' | tr -d '"' | sort -u > files.txt
echo "files: $(wc -l < files.txt)"
cat files.txt | xargs -P 14 -n 4 python3 $D/parse_pubmed.py $D/raw $D/jsonl >> parse.log 2>&1
echo "done: $(ls $D/jsonl/*.jsonl.gz | wc -l) files, $(du -sh $D/jsonl | cut -f1)"
