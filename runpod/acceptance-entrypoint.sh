#!/usr/bin/env bash
set -uo pipefail

result_dir="${PUZZLEGPU_ACCEPTANCE_DIR:-/work/acceptance}"
mkdir -p "$result_dir"

{
  echo "puzzlegpu Runpod acceptance starting"
  date -u +"started_at=%Y-%m-%dT%H:%M:%SZ"
  nvidia-smi --query-gpu=name,uuid,driver_version,memory.total \
    --format=csv,noheader
} | tee "$result_dir/environment.log"

if /opt/puzzlegpu/scripts/acceptance.sh "$result_dir/run" \
    > >(tee "$result_dir/acceptance.log") \
    2> >(tee "$result_dir/acceptance.err" >&2); then
  printf '%s\n' PASS | tee "$result_dir/RESULT"
else
  status=$?
  printf 'FAIL exit=%s\n' "$status" | tee "$result_dir/RESULT"
fi

date -u +"finished_at=%Y-%m-%dT%H:%M:%SZ" | tee -a "$result_dir/environment.log"
echo "Acceptance finished; keeping the container alive for log inspection."
exec sleep infinity

