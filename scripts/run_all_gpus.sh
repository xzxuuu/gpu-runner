#!/usr/bin/env bash
set -u

if [[ $# -lt 3 ]]; then
  echo "usage: $0 MANIFEST PLAN_DIRECTORY RECEIPT_DIRECTORY [run-cuda options...]" >&2
  exit 2
fi

manifest=$1
plan_directory=$2
receipt_directory=$3
shift 3

gpu_count="${PUZZLEGPU_GPU_COUNT:-}"
if [[ -z "$gpu_count" ]]; then
  if ! command -v nvidia-smi >/dev/null 2>&1; then
    echo "nvidia-smi not found; set PUZZLEGPU_GPU_COUNT explicitly" >&2
    exit 2
  fi
  gpu_count="$(nvidia-smi --query-gpu=index --format=csv,noheader | wc -l | tr -d ' ')"
fi
if ! [[ "$gpu_count" =~ ^[1-9][0-9]*$ ]]; then
  echo "invalid GPU count: $gpu_count" >&2
  exit 2
fi

mkdir -p "$receipt_directory"
pids=()
terminate_children() {
  if [[ ${#pids[@]} -gt 0 ]]; then
    kill "${pids[@]}" 2>/dev/null || true
  fi
}
trap terminate_children INT TERM

for ((device = 0; device < gpu_count; device++)); do
  puzzlegpu run-cuda "$manifest" \
    --plan "$plan_directory" \
    --receipts "$receipt_directory" \
    --device "$device" \
    --worker-index "$device" \
    --worker-count "$gpu_count" \
    --success-on-no-match \
    "$@" &
  pids+=("$!")
done

status=0
for pid in "${pids[@]}"; do
  wait "$pid"
  code=$?
  if [[ $code -ne 0 ]]; then
    status=$code
  fi
done
exit "$status"
