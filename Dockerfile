# North Mooring · NLM SPARK 2027 PubMed/PMC system (Task 1 known-item retrieval, Task 2 grounded synthesis)
# Zero egress at run time: open-weight model + local indexes only.
FROM ollama/ollama:0.12.6
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip3 install --no-cache-dir --break-system-packages tantivy==0.26.2 numpy
WORKDIR /spark
COPY src/ /spark/src/
COPY run.sh /spark/run.sh
# Model weights are baked in at build time (open-weight Qwen3-32B, Apache-2.0).
RUN (ollama serve >/dev/null 2>&1 &) && sleep 8 && ollama pull qwen3:32b
# Indexes are mounted at /data (build them with scripts/ from public NLM sources; see README).
ENTRYPOINT ["/bin/bash", "/spark/run.sh"]
