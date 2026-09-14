#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 IMAGE_BY_DIGEST [SBOM_OUTPUT]" >&2
  exit 2
fi

image=$1
sbom_output=${2:-}
if ! [[ "$image" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "image must be referenced by an immutable repository@sha256 digest" >&2
  exit 2
fi

user=$(docker image inspect --format '{{.Config.User}}' "$image")
architecture=$(docker image inspect --format '{{.Architecture}}' "$image")
entrypoint=$(docker image inspect --format '{{json .Config.Entrypoint}}' "$image")
if [[ "$user" != "puzzlegpu" && "$user" != "10001" ]]; then
  echo "unexpected image user: $user" >&2
  exit 1
fi
if [[ "$architecture" != "amd64" ]]; then
  echo "Google G2 requires an amd64 image; found: $architecture" >&2
  exit 1
fi
if [[ "$entrypoint" != '["puzzlegpu"]' ]]; then
  echo "unexpected image entrypoint: $entrypoint" >&2
  exit 1
fi

# Doctor runs all CPU and native host vectors without requiring a GPU.
docker run --rm --network none "$image" doctor

# The production image must not contain common local secret/search artifacts.
docker run --rm --network none --entrypoint /bin/sh "$image" -c '
  set -eu
  test -x /usr/local/bin/puzzlegpu-cuda
  test -x /opt/puzzlegpu/scripts/acceptance.sh
  if find /opt/puzzlegpu -type f \( \
      -name "*.puzzlegpu.zip" -o -name "*.pgbatch" -o -name "*.MATCH-PRIVATE.txt" -o \
      -name "*.pem" -o -name "*.key" -o -name ".env" -o -name ".DS_Store" \
    \) -print -quit | grep -q .; then
    echo "forbidden local/search artifact found in image" >&2
    exit 1
  fi
'

if [[ -n "$sbom_output" ]]; then
  if ! docker sbom --help >/dev/null 2>&1; then
    echo "docker sbom is unavailable; install an SBOM plugin or omit SBOM_OUTPUT" >&2
    exit 2
  fi
  docker sbom --format spdx-json "$image" >"$sbom_output"
  test -s "$sbom_output"
fi

printf 'IMAGE AUDIT OK\nuser=%s\narchitecture=%s\nentrypoint=%s\n' \
  "$user" "$architecture" "$entrypoint"
