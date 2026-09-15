#!/usr/bin/env bash
set -uo pipefail

result_dir="${PUZZLEGPU_ACCEPTANCE_DIR:-/work/acceptance}"
public_dir="$result_dir/public"
result_port="${PUZZLEGPU_RESULT_PORT:-8000}"
result_ttl_seconds="${PUZZLEGPU_RESULT_TTL_SECONDS:-180}"
max_seconds="${PUZZLEGPU_ACCEPTANCE_MAX_SECONDS:-300}"
mkdir -p "$result_dir" "$public_dir"
[[ "$result_ttl_seconds" =~ ^[0-9]+$ && "$result_ttl_seconds" -ge 30 && "$result_ttl_seconds" -le 1800 ]] || exit 64
[[ "$max_seconds" =~ ^[0-9]+$ && "$max_seconds" -ge 30 && "$max_seconds" -le 1800 ]] || exit 64

# Expose startup state immediately. This makes image-pull/startup success
# independently observable even while the GPU fixtures are still running.
printf '%s\n' RUNNING > "$public_dir/RESULT"
python3 /opt/puzzlegpu/scripts/serve_bounded_results.py \
  --port "$result_port" --directory "$public_dir" \
  --ttl-seconds "$((max_seconds + result_ttl_seconds))" \
  > "$result_dir/http.log" 2>&1 &
status_server_pid=$!
stop_status_server() {
  kill "$status_server_pid" 2>/dev/null || true
  wait "$status_server_pid" 2>/dev/null || true
}
trap stop_status_server EXIT

{
  echo "puzzlegpu Runpod acceptance starting"
  date -u +"started_at=%Y-%m-%dT%H:%M:%SZ"
  nvidia-smi --query-gpu=name,uuid,driver_version,memory.total \
    --format=csv,noheader
} | tee "$result_dir/environment.log" "$public_dir/environment.log"

if timeout --signal=TERM --kill-after=15s "${max_seconds}s" \
    /opt/puzzlegpu/scripts/acceptance.sh "$result_dir/run" \
    > >(tee "$result_dir/acceptance.log") \
    2> >(tee "$result_dir/acceptance.err" >&2); then
  printf '%s\n' PASS | tee "$result_dir/RESULT" "$public_dir/RESULT"
else
  status=$?
  printf 'FAIL exit=%s\n' "$status" | tee "$result_dir/RESULT" "$public_dir/RESULT"
  grep -E '^(ERROR:|PUZZLEGPU_ACCEPTANCE_FAILED )' "$result_dir/acceptance.err" \
    > "$public_dir/diagnostic.txt" || true
fi

date -u +"finished_at=%Y-%m-%dT%H:%M:%SZ" \
  | tee -a "$result_dir/environment.log" "$public_dir/environment.log"
echo "Acceptance finished; serving the sanitized result on port $result_port."
stop_status_server
trap - EXIT
exec python3 /opt/puzzlegpu/scripts/serve_bounded_results.py \
  --port "$result_port" --directory "$public_dir" --ttl-seconds "$result_ttl_seconds"
