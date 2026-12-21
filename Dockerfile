# North Mooring · NLM SPARK 2027 PubMed/PMC system (Task 1 known-item retrieval, Task 2 grounded synthesis)
# Zero egress at run time: open-weight model + local indexes only.
#   docker build --target runtime -t northmooring-spark:runtime .   (weights mounted at /root/.ollama)
#   docker build -t northmooring-spark .                            (weights baked in, about 20 GB more)
FROM ollama/ollama:0.12.6@sha256:a61a8fd395dbb931cc8cb1b5da7a2510746575c87113fdc45b647ee59ef7f808 AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip3 install --no-cache-dir --break-system-packages tantivy==0.26.2 numpy==2.3.5
WORKDIR /spark
COPY src/ /spark/src/
COPY run.sh /spark/run.sh
# Open-weight Qwen3-32B (Apache-2.0). MODEL_ID = sha256 of the model manifest, checked at every start.
ARG MODEL=qwen3:32b
ARG MODEL_ID=030ee887880fc378860c2dd35101da424377520441ae4bfe7be6deff8ade7840
ENV MODEL=$MODEL MODEL_ID=$MODEL_ID OLLAMA_KEEP_ALIVE=-1
# Indexes are mounted at /data (build them with scripts/ from public NLM sources; see README).
ENTRYPOINT ["/bin/bash", "/spark/run.sh"]

FROM runtime AS full
RUN (ollama serve >/tmp/serve.log 2>&1 &) && for i in $(seq 60); do ollama list >/dev/null 2>&1 && break; sleep 1; done \
 && ollama pull "$MODEL" >/tmp/pull.log 2>&1 || { tail -c 2000 /tmp/pull.log; exit 1; }; \
 bash /spark/run.sh verify
