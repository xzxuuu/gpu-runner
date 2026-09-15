#!/usr/bin/env bash
set -euo pipefail

result_dir="${PUZZLEGPU_TUNING_DIR:-/work/tuning}"
port="${PUZZLEGPU_RESULT_PORT:-8000}"
result_ttl_seconds="${PUZZLEGPU_RESULT_TTL_SECONDS:-180}"
mkdir -p "$result_dir/public" "$result_dir/private"
[[ "$result_ttl_seconds" =~ ^[0-9]+$ && "$result_ttl_seconds" -ge 30 && "$result_ttl_seconds" -le 1800 ]] || exit 64
serve() {
  exec python3 /opt/puzzlegpu/scripts/serve_bounded_results.py \
    --port "$port" --directory "$result_dir/public" --ttl-seconds "$result_ttl_seconds"
}
python3 /opt/puzzlegpu/scripts/create_benchmark_fixture.py "$result_dir/private/fixture"
python3 -m puzzlegpu.cli export-native \
  "$result_dir/private/fixture/manifest.json" \
  --plan "$result_dir/private/fixture/plan" \
  --output "$result_dir/private/tuning.pgbatch"

results='[]'
for batch_tasks in 16 64 256; do
  for capacity in 1048576 4194304 8388608; do
    for trial in 1 2 3; do
      set +e
      output=$(/usr/local/bin/puzzlegpu-cuda \
        --batch "$result_dir/private/tuning.pgbatch" --device 0 \
        --batch-tasks "$batch_tasks" --capacity "$capacity" \
        2> "$result_dir/private/b${batch_tasks}-c${capacity}-t${trial}.err")
      status=$?
      set -e
      if [[ $status -ne 1 ]]; then
        printf 'FAIL batch_tasks=%s capacity=%s trial=%s exit=%s\n' \
          "$batch_tasks" "$capacity" "$trial" "$status" > "$result_dir/public/RESULT"
        serve
      fi
      line=$(printf '%s\n' "$output" | awk -F '\t' '$1 == "RESULT" {print $0}')
      IFS=$'\t' read -r _ outcome orders wallets seconds <<< "$line"
      item=$(python3 -c 'import json,sys; print(json.dumps({"batch_tasks":int(sys.argv[1]),"capacity":int(sys.argv[2]),"trial":int(sys.argv[3]),"orders":int(sys.argv[4]),"wallets":int(sys.argv[5]),"seconds":float(sys.argv[6])}))' "$batch_tasks" "$capacity" "$trial" "$orders" "$wallets" "$seconds")
      results=$(python3 -c 'import json,sys; a=json.loads(sys.argv[1]); a.append(json.loads(sys.argv[2])); print(json.dumps(a))' "$results" "$item")
    done
  done
done
python3 - "$results" > "$result_dir/public/tuning.json" <<'PY'
import json,statistics,sys
rows=json.loads(sys.argv[1]); groups={}
for row in rows: groups.setdefault((row["batch_tasks"],row["capacity"]),[]).append(row)
summary=[]
for (batch,capacity),trials in sorted(groups.items()):
    median=statistics.median(x["seconds"] for x in trials)
    summary.append({"batch_tasks":batch,"capacity":capacity,"median_seconds":median,"median_orders_per_second":trials[0]["orders"]/median,"trials":trials})
print(json.dumps({"schema":"puzzlegpu.tuning/v1","results":summary},indent=2))
PY
printf 'PASS\n' > "$result_dir/public/RESULT"
serve
