#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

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

if ! docker compose version >/dev/null 2>&1; then
  compose_version=v2.40.3
  asset=docker-compose-linux-aarch64
  download_dir=$(mktemp -d)
  curl -fsSL --retry 3 "https://github.com/docker/compose/releases/download/${compose_version}/${asset}" -o "${download_dir}/${asset}"
  curl -fsSL --retry 3 "https://github.com/docker/compose/releases/download/${compose_version}/${asset}.sha256" -o "${download_dir}/${asset}.sha256"
  (cd "$download_dir" && sha256sum -c "${asset}.sha256")
  install -D -m 0755 "${download_dir}/${asset}" /usr/local/lib/docker/cli-plugins/docker-compose
fi

docker compose version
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
