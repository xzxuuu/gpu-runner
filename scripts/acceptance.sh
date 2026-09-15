#!/usr/bin/env bash
set -euo pipefail

trap 'status=$?; printf "PUZZLEGPU_ACCEPTANCE_FAILED exit=%s line=%s command=%q\n" "$status" "$LINENO" "$BASH_COMMAND" >&2' ERR

runner_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${PYTHON_BIN:-python3}"
native_bin="${PUZZLEGPU_NATIVE:-/usr/local/bin/puzzlegpu-cuda}"
production_batch_tasks="${PUZZLEGPU_BATCH_TASKS:-64}"
production_capacity="${PUZZLEGPU_CAPACITY:-8388608}"
work_dir="${1:-$(mktemp -d "${TMPDIR:-/tmp}/puzzlegpu-acceptance.XXXXXX")}"
remove_work=0
if [[ $# -eq 0 ]]; then
  remove_work=1
fi
cleanup() {
  if [[ $remove_work -eq 1 ]]; then
    rm -rf "$work_dir"
  fi
}
trap cleanup EXIT

export PYTHONPATH="$runner_root/src${PYTHONPATH:+:$PYTHONPATH}"
"$python_bin" "$runner_root/scripts/create_acceptance_fixture.py" "$work_dir/fixtures"
"$python_bin" -m puzzlegpu.cli export-native \
  "$work_dir/fixtures/negative/manifest.json" \
  --plan "$work_dir/fixtures/negative/plan" \
  --output "$work_dir/acceptance-negative.pgbatch"
"$python_bin" -m puzzlegpu.cli doctor --native "$native_bin"

"$python_bin" -m puzzlegpu.cli run-cpu "$work_dir/fixtures/negative/manifest.json" \
  --plan "$work_dir/fixtures/negative/plan" \
  --receipts "$work_dir/cpu-negative" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli run-cuda "$work_dir/fixtures/negative/manifest.json" \
  --plan "$work_dir/fixtures/negative/plan" \
  --receipts "$work_dir/cuda-negative" \
  --native "$native_bin" \
  --batch-tasks "$production_batch_tasks" \
  --capacity "$production_capacity" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit "$work_dir/fixtures/negative/manifest.json" \
  --plan "$work_dir/fixtures/negative/plan" \
  --receipts "$work_dir/cpu-negative"
"$python_bin" -m puzzlegpu.cli audit "$work_dir/fixtures/negative/manifest.json" \
  --plan "$work_dir/fixtures/negative/plan" \
  --receipts "$work_dir/cuda-negative"

"$python_bin" -m puzzlegpu.cli run-cuda "$work_dir/fixtures/planted/manifest.json" \
  --plan "$work_dir/fixtures/planted/plan" \
  --receipts "$work_dir/cuda-planted" \
  --native "$native_bin" \
  --batch-tasks "$production_batch_tasks" \
  --capacity "$production_capacity" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit "$work_dir/fixtures/planted/manifest.json" \
  --plan "$work_dir/fixtures/planted/plan" \
  --receipts "$work_dir/cuda-planted"

# Prove the manifest-bound path reaches the native kernel and independent CPU
# verifier by recovering the same mnemonic at address index one.
"$python_bin" -m puzzlegpu.cli run-cuda \
  "$work_dir/fixtures/planted-index-one/manifest.json" \
  --plan "$work_dir/fixtures/planted-index-one/plan" \
  --receipts "$work_dir/cuda-planted-index-one" \
  --native "$native_bin" \
  --batch-tasks "$production_batch_tasks" \
  --capacity "$production_capacity" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit \
  "$work_dir/fixtures/planted-index-one/manifest.json" \
  --plan "$work_dir/fixtures/planted-index-one/plan" \
  --receipts "$work_dir/cuda-planted-index-one"

# Atomic Wallet historically exposed the Ethereum address from the BIP32
# master key itself. Prove that zero-child path mode reaches CUDA and is then
# independently verified by the CPU implementation.
"$python_bin" -m puzzlegpu.cli run-cuda \
  "$work_dir/fixtures/planted-atomic-master/manifest.json" \
  --plan "$work_dir/fixtures/planted-atomic-master/plan" \
  --receipts "$work_dir/cuda-planted-atomic-master" \
  --native "$native_bin" \
  --batch-tasks "$production_batch_tasks" \
  --capacity "$production_capacity" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit \
  "$work_dir/fixtures/planted-atomic-master/manifest.json" \
  --plan "$work_dir/fixtures/planted-atomic-master/plan" \
  --receipts "$work_dir/cuda-planted-atomic-master"

# Prove one PBKDF2 seed is checked against an ordered manifest-bound path set,
# and that the fourth path is reported for independent CPU reconstruction.
"$python_bin" -m puzzlegpu.cli run-cuda \
  "$work_dir/fixtures/planted-multi-path/manifest.json" \
  --plan "$work_dir/fixtures/planted-multi-path/plan" \
  --receipts "$work_dir/cuda-planted-multi-path" \
  --native "$native_bin" \
  --batch-tasks "$production_batch_tasks" \
  --capacity "$production_capacity" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit \
  "$work_dir/fixtures/planted-multi-path/manifest.json" \
  --plan "$work_dir/fixtures/planted-multi-path/plan" \
  --receipts "$work_dir/cuda-planted-multi-path"

# Repeated-word fixtures prove that raw occurrence ranks are canonically
# deduplicated on-device and that the resulting coverage matches the CPU loop.
for backend in cpu cuda; do
  extra_args=()
  if [[ $backend == cuda ]]; then
    extra_args=(--native "$native_bin" --batch-tasks "$production_batch_tasks" --capacity "$production_capacity")
  fi
  "$python_bin" -m puzzlegpu.cli "run-$backend" \
    "$work_dir/fixtures/negative-repeat/manifest.json" \
    --plan "$work_dir/fixtures/negative-repeat/plan" \
    --receipts "$work_dir/$backend-negative-repeat" \
    "${extra_args[@]}" --success-on-no-match
  "$python_bin" -m puzzlegpu.cli audit \
    "$work_dir/fixtures/negative-repeat/manifest.json" \
    --plan "$work_dir/fixtures/negative-repeat/plan" \
    --receipts "$work_dir/$backend-negative-repeat"
done
"$python_bin" -m puzzlegpu.cli run-cuda \
  "$work_dir/fixtures/planted-repeat/manifest.json" \
  --plan "$work_dir/fixtures/planted-repeat/plan" \
  --receipts "$work_dir/cuda-planted-repeat" \
  --native "$native_bin" \
  --batch-tasks "$production_batch_tasks" \
  --capacity "$production_capacity" \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit \
  "$work_dir/fixtures/planted-repeat/manifest.json" \
  --plan "$work_dir/fixtures/planted-repeat/plan" \
  --receipts "$work_dir/cuda-planted-repeat"

# This fixture places the planted hit in task 20. With the production defaults,
# it is after the first 16-task batch and after the first 1,048,576-rank chunk
# of its batch. It proves positive-result attribution across both boundaries.
"$python_bin" -m puzzlegpu.cli run-cuda \
  "$work_dir/fixtures/planted-boundary/manifest.json" \
  --plan "$work_dir/fixtures/planted-boundary/plan" \
  --receipts "$work_dir/cuda-planted-boundary" \
  --native "$native_bin" \
  --batch-tasks 16 \
  --capacity 1048576 \
  --success-on-no-match
"$python_bin" -m puzzlegpu.cli audit \
  "$work_dir/fixtures/planted-boundary/manifest.json" \
  --plan "$work_dir/fixtures/planted-boundary/plan" \
  --receipts "$work_dir/cuda-planted-boundary"

"$python_bin" "$runner_root/scripts/verify_acceptance.py" "$work_dir"

# The ordered-rail path has a different ordinal decoder from permutation tasks.
# Its planted hit is beyond the first 1,048,576-candidate capacity chunk.
"$python_bin" "$runner_root/scripts/create_rail_acceptance_fixture.py" \
  "$work_dir/rail-fixture"
set +e
"$native_bin" --rail "$work_dir/rail-fixture/rail.tsv" \
  --start 0 --stop 1500000 --capacity 1048576 \
  > "$work_dir/rail-native.out" 2> "$work_dir/rail-native.err"
rail_status=$?
set -e
if [[ $rail_status -ne 0 ]]; then
  cat "$work_dir/rail-native.err" >&2
  exit "$rail_status"
fi
set +e
"$native_bin" --rail "$work_dir/rail-fixture/rail.tsv" \
  --start 0 --stop 100000 --capacity 1048576 \
  > "$work_dir/rail-negative.out" 2> "$work_dir/rail-negative.err"
rail_negative_status=$?
set -e
if [[ $rail_negative_status -ne 1 ]]; then
  cat "$work_dir/rail-negative.err" >&2
  printf 'ordered-rail negative acceptance returned exit %s, expected 1\n' \
    "$rail_negative_status" >&2
  exit 1
fi
"$python_bin" "$runner_root/scripts/verify_rail_acceptance.py" \
  "$work_dir/rail-fixture" "$work_dir/rail-native.out" \
  "$work_dir/rail-negative.out"
