#!/usr/bin/env bash
set -euo pipefail

runner_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -n "${PYTHON_BIN:-}" ]]; then
  python_bin="$PYTHON_BIN"
elif [[ -x "$runner_root/.venv/bin/python" ]]; then
  python_bin="$runner_root/.venv/bin/python"
else
  python_bin=python3
fi
cxx_bin="${CXX_BIN:-}"
if [[ -z "$cxx_bin" ]]; then
  if command -v clang++ >/dev/null 2>&1; then
    cxx_bin=clang++
  else
    cxx_bin=c++
  fi
fi
build_dir="$(mktemp -d "${TMPDIR:-/tmp}/puzzlegpu-test.XXXXXX")"
trap 'rm -rf "$build_dir"' EXIT

export PYTHONPATH="$runner_root/src${PYTHONPATH:+:$PYTHONPATH}"
"$python_bin" -m compileall -q "$runner_root/src" "$runner_root/scripts" "$runner_root/tests"
"$python_bin" -m unittest discover -s "$runner_root/tests" -v
"$python_bin" "$runner_root/scripts/verify_vendor.py"

"$cxx_bin" -std=c++17 -O2 -Wall -Wextra -Wpedantic \
  -I"$runner_root/native" \
  "$runner_root/native/selftest.cpp" \
  -o "$build_dir/puzzlegpu-host-selftest"
"$build_dir/puzzlegpu-host-selftest"

if "$python_bin" -c 'import ruff' >/dev/null 2>&1; then
  "$python_bin" -m ruff check \
    "$runner_root/src" "$runner_root/scripts" "$runner_root/tests" "$runner_root/cloud"
fi
