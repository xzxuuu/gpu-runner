#!/usr/bin/env bash
set -uo pipefail

umask 077
branch="${PUZZLEGPU_BRANCH:-}"
result_port="${PUZZLEGPU_RESULT_PORT:-8000}"
batch_tasks="${PUZZLEGPU_BATCH_TASKS:-64}"
capacity="${PUZZLEGPU_CAPACITY:-8388608}"
max_run_seconds="${PUZZLEGPU_MAX_RUN_SECONDS:-2400}"
result_ttl_seconds="${PUZZLEGPU_RESULT_TTL_SECONDS:-300}"
run_dir="${PUZZLEGPU_RUN_DIR:-/work/run}"
public_dir="$run_dir/public"
private_dir="$run_dir/private"
receipts_dir="$private_dir/receipts"
mkdir -p "$public_dir" "$receipts_dir"

[[ "$max_run_seconds" =~ ^[0-9]+$ && "$max_run_seconds" -ge 60 && "$max_run_seconds" -le 14400 ]] || exit 64
[[ "$result_ttl_seconds" =~ ^[0-9]+$ && "$result_ttl_seconds" -ge 30 && "$result_ttl_seconds" -le 1800 ]] || exit 64

serve() {
  exec python3 /opt/puzzlegpu/scripts/serve_bounded_results.py \
    --port "$result_port" --directory "$public_dir" --ttl-seconds "$result_ttl_seconds"
}

fail() {
  printf 'ERROR\n' > "$public_dir/RESULT"
  python3 - "$1" "$public_dir/status.json" <<'PY'
import json,sys
json.dump({"schema":"puzzlegpu.runpod-status/v1","status":"error","stage":sys.argv[1]},open(sys.argv[2],"w"),sort_keys=True)
PY
  serve
}

case "$branch" in
  synthetic-canary)
    job_dir="$private_dir/synthetic-canary"
    python3 /opt/puzzlegpu/scripts/create_benchmark_fixture.py "$job_dir" \
      > "$private_dir/fixture.log" 2>&1 || fail fixture
    ;;
  *)
    job_dir="/opt/puzzlegpu/jobs/production"
    test -r "$job_dir/branch" || fail configuration
    image_branch=$(cat "$job_dir/branch")
    [[ -n "$branch" && "$branch" == "$image_branch" ]] || fail configuration
    ;;
esac

test -r "$job_dir/manifest.json" -a -r "$job_dir/plan/index.json" || fail job

# Refuse completed stable artifacts even if an operator selects an old branch.
if [[ "$branch" != synthetic-canary ]]; then
  manifest_id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["manifest_id"])' "$job_dir/manifest.json") || fail duplicate_gate
  python3 /opt/puzzlegpu/scripts/check_completed_runs.py \
    --ledger /opt/puzzlegpu/runs/completed-runs.json --reject-manifest "$manifest_id" \
    > "$private_dir/duplicate-gate.json" || fail duplicate_gate
fi

started_epoch=$(date +%s)
if ! timeout --signal=TERM --kill-after=30s "${max_run_seconds}s" \
  puzzlegpu run-cuda "$job_dir/manifest.json" \
    --plan "$job_dir/plan" \
    --receipts "$receipts_dir" \
    --device 0 \
    --batch-tasks "$batch_tasks" \
    --capacity "$capacity" \
    --success-on-no-match \
    > "$private_dir/run.log" 2> "$private_dir/run.err"; then
  fail execution
fi
if ! puzzlegpu audit "$job_dir/manifest.json" \
    --plan "$job_dir/plan" \
    --receipts "$receipts_dir" \
    > "$private_dir/audit.json" 2> "$private_dir/audit.err"; then
  fail audit
fi
python3 /opt/puzzlegpu/scripts/summarize_receipts.py "$receipts_dir" \
  --branch "$branch" --output "$public_dir/summary.json" || fail summary
tar -C "$receipts_dir" -cf "$private_dir/receipts.tar" . || fail archive
openssl cms -encrypt -binary -aes-256-cbc -outform DER \
  -in "$private_dir/receipts.tar" \
  -out "$public_dir/receipts.cms" \
  /opt/puzzlegpu/receipt-recipient.pem || fail encryption
sha256sum "$public_dir/receipts.cms" | awk '{print $1}' \
  > "$public_dir/receipts.cms.sha256"

finished_epoch=$(date +%s)
python3 - "$public_dir/summary.json" "$public_dir/status.json" \
  "$started_epoch" "$finished_epoch" "$batch_tasks" "$capacity" "$result_ttl_seconds" <<'PY'
import json,sys
summary=json.load(open(sys.argv[1]))
status={
  "schema":"puzzlegpu.runpod-status/v1",
  "status":"complete",
  "outcome":summary["status"],
  "branch":summary["branch"],
  "started_epoch":int(sys.argv[3]),
  "finished_epoch":int(sys.argv[4]),
  "worker_wall_seconds":int(sys.argv[4])-int(sys.argv[3]),
  "batch_tasks":int(sys.argv[5]),
  "capacity":int(sys.argv[6]),
  "result_ttl_seconds":int(sys.argv[7]),
  "publish_deadline_epoch":int(sys.argv[4])+int(sys.argv[7]),
}
json.dump(status,open(sys.argv[2],"w"),sort_keys=True,indent=2)
open(sys.argv[2],"a").write("\n")
PY
printf 'COMPLETE\n' > "$public_dir/RESULT"
serve
