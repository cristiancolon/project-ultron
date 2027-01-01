FROM python:3.12-slim

ARG TARGETARCH
RUN if [ "$TARGETARCH" = "amd64" ]; then \
      pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu 'torch==2.6.0+cpu'; \
    else \
      pip install --no-cache-dir 'torch==2.6.0'; \
    fi
RUN pip install --no-cache-dir 'transformers==4.52.4' 'safetensors==0.5.3'

WORKDIR /app
COPY bench/llm.py /app/llm.py
USER 65532:65532
ENV HOME=/tmp HF_HOME=/tmp/huggingface HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
ENTRYPOINT ["python", "/app/llm.py"]
