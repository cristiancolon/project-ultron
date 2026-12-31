FROM python:3.12-slim

WORKDIR /app
COPY bench/smoke.py /app/smoke.py
RUN chmod 644 /app/smoke.py
USER 65532:65532
ENTRYPOINT ["python", "/app/smoke.py"]
