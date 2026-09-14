#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 4 ]]; then
  echo "usage: $0 JOB_NAME REGION PROJECT_ID JOB_JSON" >&2
  exit 2
fi

job_name=$1
region=$2
project_id=$3
job_json=$4

gcloud batch jobs submit "$job_name" \
  --location "$region" \
  --project "$project_id" \
  --config "$job_json"
