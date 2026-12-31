#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."
download_dir=$(mktemp -d)

cleanup() {
  docker compose down >/dev/null 2>&1 || true
  if [[ -n "${download_dir:-}" ]]; then
    rm -rf "$download_dir"
  fi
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

docker compose version
docker buildx version
docker compose up -d --build
docker compose build controller
mkdir -p bench/results
docker compose run --rm --no-deps controller > bench/results/aws-smoke.json

python3 - <<'PY'
import json
from pathlib import Path

report = json.loads(Path('bench/results/aws-smoke.json').read_text())
summary = {
    'output_match': report['match_within_1e-12'],
    'max_absolute_error': report['max_absolute_error'],
    'worker_limits_observed': report['worker_limits_observed'],
    'worker_architectures': [item['architecture'] for item in report['workers']],
    'worker_memory_limits': [item['memory_max_bytes'] for item in report['workers']],
    'worker_cpu_limits': [item['cpu_max'] for item in report['workers']],
}
print(json.dumps(summary, indent=2))
if not summary['output_match'] or not summary['worker_limits_observed']:
    raise SystemExit('Smoke output or resource-limit gate failed')
PY
