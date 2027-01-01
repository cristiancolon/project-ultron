#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."
download_dir=$(mktemp -d)

cleanup() {
  docker compose -f compose.llm.yaml down >/dev/null 2>&1 || true
  rm -rf "$download_dir"
}
trap cleanup EXIT

for _ in $(seq 1 24); do
  if systemctl is-active --quiet docker; then
    break
  fi
  sleep 5
done
docker version >/dev/null

compose_version=v2.40.3
asset=docker-compose-linux-aarch64
curl -fsSL --retry 3 "https://github.com/docker/compose/releases/download/${compose_version}/${asset}" -o "${download_dir}/${asset}"
curl -fsSL --retry 3 "https://github.com/docker/compose/releases/download/${compose_version}/${asset}.sha256" -o "${download_dir}/${asset}.sha256"
(cd "$download_dir" && sha256sum -c "${asset}.sha256")
install -D -m 0755 "${download_dir}/${asset}" /usr/local/lib/docker/cli-plugins/docker-compose

buildx_version=v0.30.1
asset="buildx-${buildx_version}.linux-arm64"
curl -fsSL --retry 3 "https://github.com/docker/buildx/releases/download/${buildx_version}/${asset}" -o "${download_dir}/${asset}"
printf '%s  %s\n' '31d012d52d6df68aef4b55db62330967b562811f0de30cdfaa4505f314797c76' "${download_dir}/${asset}" | sha256sum -c -
install -D -m 0755 "${download_dir}/${asset}" /usr/local/lib/docker/cli-plugins/docker-buildx

python3 bench/fetch-model.py
mkdir -p bench/results
if ! docker compose -f compose.llm.yaml build worker0 > bench/results/aws-llm-build.log 2>&1; then
  tail -80 bench/results/aws-llm-build.log
  exit 1
fi
docker compose -f compose.llm.yaml up -d --no-build worker0 worker1 worker2 worker3
docker compose -f compose.llm.yaml run --rm --no-deps controller > bench/results/aws-llm.json

python3 - <<'PY'
import json
from pathlib import Path

report = json.loads(Path('bench/results/aws-llm.json').read_text())
summary = {
    'all_tokens_match': report['all_tokens_match'],
    'max_absolute_logit_error': report['max_absolute_logit_error'],
    'worker_limits_observed': report['worker_limits_observed'],
    'reference_median_ms': report['reference_median_ms'],
    'distributed_median_ms': report['distributed_median_ms'],
    'worker_architectures': [item['architecture'] for item in report['workers']],
    'worker_memory_peaks': [item['memory_peak_bytes'] for item in report['workers']],
}
print(json.dumps(summary, indent=2))
if not summary['all_tokens_match'] or summary['max_absolute_logit_error'] > 1e-3 or not summary['worker_limits_observed']:
    raise SystemExit('Model output or resource-limit gate failed')
PY
