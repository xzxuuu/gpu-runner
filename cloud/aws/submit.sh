#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 8 ]]; then
  echo "usage: $0 JOB_NAME QUEUE JOB_DEFINITION WORKERS BUNDLE_S3_URI BUNDLE_SHA256 RECEIPTS_S3_PREFIX REGION" >&2
  exit 2
fi

job_name=$1
queue=$2
job_definition=$3
workers=$4
bundle_uri=$5
bundle_sha256=$6
receipts_uri=$7
region=$8

if ! [[ "$workers" =~ ^[1-9][0-9]*$ ]] || ((workers > 10000)); then
  echo "AWS Batch array size must be between 1 and 10000" >&2
  exit 2
fi
if ! [[ "$bundle_sha256" =~ ^[0-9a-f]{64}$ ]]; then
  echo "bundle SHA-256 must be 64 lowercase hexadecimal digits" >&2
  exit 2
fi
if [[ "$bundle_uri" != s3://* ]] || [[ "$receipts_uri" != s3://* ]]; then
  echo "AWS Batch bundle and receipt locations must use s3://" >&2
  exit 2
fi

arguments=(
  --job-name "$job_name"
  --job-queue "$queue"
  --job-definition "$job_definition"
  --parameters
  "bundle_uri=$bundle_uri,bundle_sha256=$bundle_sha256,receipts_uri=$receipts_uri,worker_count=$workers"
  --region "$region"
)
if ((workers > 1)); then
  arguments+=(--array-properties "size=$workers")
fi
aws batch submit-job "${arguments[@]}"
