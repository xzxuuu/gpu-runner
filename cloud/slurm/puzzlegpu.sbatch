#!/usr/bin/env bash
#SBATCH --job-name=puzzlegpu
#SBATCH --array=0-3
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=24:00:00
#SBATCH --requeue

set -euo pipefail

: "${PUZZLEGPU_IMAGE:?set PUZZLEGPU_IMAGE to an OCI/SIF image}"
: "${PUZZLEGPU_BUNDLE_URI:?set PUZZLEGPU_BUNDLE_URI}"
: "${PUZZLEGPU_BUNDLE_SHA256:?set PUZZLEGPU_BUNDLE_SHA256}"
: "${PUZZLEGPU_RECEIPTS_URI:?set PUZZLEGPU_RECEIPTS_URI}"

export PUZZLEGPU_WORKER_INDEX="$SLURM_ARRAY_TASK_ID"
export PUZZLEGPU_WORKER_COUNT="$SLURM_ARRAY_TASK_COUNT"

apptainer run --nv "$PUZZLEGPU_IMAGE" \
  run-cloud \
  --bundle-uri "$PUZZLEGPU_BUNDLE_URI" \
  --bundle-sha256 "$PUZZLEGPU_BUNDLE_SHA256" \
  --receipts-uri "$PUZZLEGPU_RECEIPTS_URI"
