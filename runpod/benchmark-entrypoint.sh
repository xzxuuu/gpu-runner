#!/usr/bin/env bash
set -euo pipefail

result_dir="${PUZZLEGPU_BENCHMARK_DIR:-/work/benchmark}"
port="${PUZZLEGPU_RESULT_PORT:-8000}"
result_ttl_seconds="${PUZZLEGPU_RESULT_TTL_SECONDS:-180}"
mkdir -p "$result_dir/public" "$result_dir/private"
[[ "$result_ttl_seconds" =~ ^[0-9]+$ && "$result_ttl_seconds" -ge 30 && "$result_ttl_seconds" -le 1800 ]] || exit 64
serve() {
  exec python3 /opt/puzzlegpu/scripts/serve_bounded_results.py \
    --port "$port" --directory "$result_dir/public" --ttl-seconds "$result_ttl_seconds"
}
gpu_json=$(nvidia-smi --query-gpu=name,uuid,driver_version,memory.total \
  --format=csv,noheader,nounits | python3 -c \
  'import json,sys; p=[x.strip() for x in sys.stdin.read().strip().split(",")]; print(json.dumps({"name":p[0],"uuid":p[1],"driver":p[2],"memory_mib":int(p[3])}))')
benchmarks='[]'
for path_count in 1 4 8; do
  fixture="$result_dir/private/fixture-${path_count}"
  batch="$result_dir/private/benchmark-${path_count}.pgbatch"
  python3 /opt/puzzlegpu/scripts/create_benchmark_fixture.py \
    "$fixture" --path-count "$path_count"
  python3 -m puzzlegpu.cli export-native \
    "$fixture/manifest.json" --plan "$fixture/plan" --output "$batch"
  trials='[]'
  for trial in 1 2 3; do
    set +e
    output=$(/usr/local/bin/puzzlegpu-cuda \
      --batch "$batch" --device 0 --batch-tasks 16 --capacity 1048576 \
      2>"$result_dir/private/p${path_count}-trial-${trial}.err")
    status=$?
    set -e
    if [[ $status -ne 1 ]]; then
      printf 'FAIL paths=%s trial=%s exit=%s\n' "$path_count" "$trial" "$status" > "$result_dir/public/RESULT"
      grep '^ERROR:' "$result_dir/private/p${path_count}-trial-${trial}.err" \
        > "$result_dir/public/diagnostic.txt" || true
      serve
    fi
    result=$(printf '%s\n' "$output" | awk -F '\t' '$1 == "RESULT" {print $0}')
    IFS=$'\t' read -r _ outcome orders wallets seconds <<< "$result"
    trial_json=$(python3 -c 'import json,sys; print(json.dumps({"trial":int(sys.argv[1]),"outcome":sys.argv[2],"orders":int(sys.argv[3]),"wallets":int(sys.argv[4]),"seconds":float(sys.argv[5]),"orders_per_second":int(sys.argv[3])/float(sys.argv[5]),"wallets_per_second":int(sys.argv[4])/float(sys.argv[5])}))' "$trial" "$outcome" "$orders" "$wallets" "$seconds")
    trials=$(python3 -c 'import json,sys; a=json.loads(sys.argv[1]); a.append(json.loads(sys.argv[2])); print(json.dumps(a))' "$trials" "$trial_json")
  done
  benchmark=$(python3 -c 'import json,statistics,sys; p=int(sys.argv[1]); t=json.loads(sys.argv[2]); print(json.dumps({"path_count":p,"trials":t,"median_orders_per_second":statistics.median(x["orders_per_second"] for x in t),"median_wallets_per_second":statistics.median(x["wallets_per_second"] for x in t)}))' "$path_count" "$trials")
  benchmarks=$(python3 -c 'import json,sys; a=json.loads(sys.argv[1]); a.append(json.loads(sys.argv[2])); print(json.dumps(a))' "$benchmarks" "$benchmark")
done
python3 -c 'import json,sys; print(json.dumps({"schema":"puzzlegpu.multi-path-benchmark/v1","gpu":json.loads(sys.argv[1]),"expected_orders":100154880,"benchmarks":json.loads(sys.argv[2])},indent=2))' "$gpu_json" "$benchmarks" > "$result_dir/public/benchmark.json"
printf 'PASS\n' > "$result_dir/public/RESULT"
serve
