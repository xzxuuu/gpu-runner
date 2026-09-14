#!/usr/bin/env bash
set -euo pipefail

runner_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
image_tag="${1:-puzzlegpu:local}"
profile="${2:-portable}"
image_platform="${PUZZLEGPU_IMAGE_PLATFORM:-linux/amd64}"

if [[ "$image_platform" != "linux/amd64" ]]; then
  echo "production GPU images must target linux/amd64" >&2
  exit 2
fi

case "$profile" in
  portable)
    cuda_version=12.9.1
    architectures='75;80;86;89;90;100;103;120;121'
    ;;
  latest)
    cuda_version=13.3.1
    architectures='75;80;86;89;90;100;103;110;120;121'
    ;;
  *)
    echo "profile must be portable or latest" >&2
    exit 2
    ;;
esac

if [[ -n "${PUZZLEGPU_CUDA_ARCHITECTURES:-}" ]]; then
  architectures=$PUZZLEGPU_CUDA_ARCHITECTURES
fi

build_image="${PUZZLEGPU_BUILD_IMAGE:-}"
runtime_image="${PUZZLEGPU_RUNTIME_IMAGE:-}"
if [[ -n "$build_image" || -n "$runtime_image" ]]; then
  if [[ -z "$build_image" || -z "$runtime_image" ]]; then
    echo "PUZZLEGPU_BUILD_IMAGE and PUZZLEGPU_RUNTIME_IMAGE must be set together" >&2
    exit 2
  fi
  if ! [[ "$build_image" =~ @sha256:[0-9a-f]{64}$ ]] ||
     ! [[ "$runtime_image" =~ @sha256:[0-9a-f]{64}$ ]]; then
    echo "explicit Docker base images must end in immutable @sha256 digests" >&2
    exit 2
  fi
fi

base_args=()
if [[ -n "$build_image" ]]; then
  base_args+=(--build-arg "BUILD_IMAGE=$build_image" "--build-arg" "RUNTIME_IMAGE=$runtime_image")
fi

docker build --pull \
  --platform "$image_platform" \
  "${base_args[@]}" \
  --build-arg "CUDA_VERSION=$cuda_version" \
  --build-arg "CUDA_ARCHITECTURES=$architectures" \
  --tag "$image_tag" \
  "$runner_root"
docker image inspect --format '{{.Id}}' "$image_tag"
