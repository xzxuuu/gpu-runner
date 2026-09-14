# Cloud portability: AWS, Google Cloud, Kubernetes, and Slurm

## What is portable and what is not

The search artifact, CUDA executable, OCI image, worker partition rule, object-store
semantics, and receipt audit are provider-neutral. The unavoidable provider-specific
pieces are GPU provisioning, image registry authentication, workload identity, array
index injection, object-store URI, quota, and pricing.

| Concern | AWS | Google Cloud | Neutral runner behavior |
|---|---|---|---|
| Managed scheduler | AWS Batch on EC2 | Google Batch | One deterministic array/task-group child per worker |
| L4 family | EC2 G6 | Compute Engine G2 | Same CUDA image, device 0 inside each task |
| Task index | `AWS_BATCH_JOB_ARRAY_INDEX` | `BATCH_TASK_INDEX` | Auto-detected |
| Task count | `AWS_BATCH_JOB_ARRAY_SIZE`; template also passes `--worker-count` | `BATCH_TASK_COUNT` | Auto-detected; single worker defaults to index 0 when count is supplied |
| Object store | `s3://` through Boto3 | `gs://` through Google Cloud Storage SDK | Same bundle and receipt names |
| Conditional create | S3 `If-None-Match: *` | GCS generation match 0 | Conflicting receipt cannot overwrite |
| Identity | ECS task/job role | VM service account / Workload Identity | No static keys in image |
| Discount capacity | EC2 Spot through Batch compute environment | `SPOT` provisioning model | Interrupted shard is retried |
| Driver | ECS GPU-optimized AMI | Batch `installGpuDrivers: true` | CUDA runtime remains inside image |

For one or a few GPUs, Google Batch has the smaller configuration surface. AWS Batch
is attractive when an account already has VPC, ECR, Batch compute environments, and
S3 controls, and its array jobs scale to 10,000 children. Availability and quota often
matter more than headline price; submit only after confirming the selected GPU exists
in the target region/zone.

## Common preparation

1. Pass local and GPU acceptance.
2. Publish the image by digest to ECR, Artifact Registry, or another accessible OCI
   registry.
3. Create and plan the manifest.
4. Bundle it:

```bash
puzzlegpu bundle manifest.json \
  --plan plan \
  --output job.puzzlegpu.zip
```

5. Record `archive_sha256` from the output.
6. Upload the archive to a private, versioned object.
7. Create a separate private receipt prefix.

Workers require outbound access to the relevant object-store API and, on first start,
the image registry. Prefer private endpoints when they are already part of the cloud
environment; do not build a complex network solely to save negligible bundle egress.

## AWS Batch

### Prerequisites

- ECR image pinned as `repository@sha256:...`.
- Managed EC2 Batch compute environment restricted to NVIDIA GPU families such as G6.
- ECS GPU-optimized Amazon Linux 2023 AMI or current managed equivalent.
- Job queue attached to that compute environment.
- S3 bucket with versioning and default encryption.
- Job role with only bundle-read and receipt get/create permissions.
- Execution role able to pull the ECR image and write normal Batch logs.

AWS began making Amazon Linux 2023 the default ECS GPU-optimized Batch AMI for new
compute environments in January 2026. Avoid new AL2-specific launch assumptions.

Edit the resource prefixes in `cloud/aws/task-role-policy.json`, create the role, then
render and register the definition:

```bash
cloud/aws/render_job_definition.py \
  --image ACCOUNT.dkr.ecr.REGION.amazonaws.com/puzzlegpu@sha256:DIGEST \
  --job-role-arn arn:aws:iam::ACCOUNT:role/PuzzleGpuJobRole \
  --execution-role-arn arn:aws:iam::ACCOUNT:role/PuzzleGpuExecutionRole \
  --output work/aws-job-definition.json

aws batch register-job-definition \
  --cli-input-json file://work/aws-job-definition.json
```

Upload and submit:

```bash
aws s3 cp job.puzzlegpu.zip s3://PRIVATE_BUCKET/jobs/JOB_ID/job.puzzlegpu.zip

cloud/aws/submit.sh \
  JOB_NAME \
  GPU_QUEUE \
  puzzlegpu:REVISION \
  WORKER_COUNT \
  s3://PRIVATE_BUCKET/jobs/JOB_ID/job.puzzlegpu.zip \
  BUNDLE_SHA256 \
  s3://PRIVATE_BUCKET/jobs/JOB_ID/receipts/ \
  REGION
```

The generated definition requests one physical GPU, 4 vCPUs, and 8 GiB per child.
Tune CPU/memory only after observing the runner; the GPU is the limiting resource.
AWS supplies array index and array size. The generated definition also passes worker
count as a Batch parameter so a non-array, one-worker submission follows the same
path; conflicting explicit/environment counts are rejected.

For Spot, configure the compute environment's allocation strategy and bid behavior,
not the job manifest. The job definition retries failed attempts three times; complete
negatives exit zero through `run-cloud` and are not retried.

Query current Spot history immediately before launch rather than copying a price from
this document:

```bash
aws ec2 describe-spot-price-history \
  --instance-types g6.xlarge \
  --product-descriptions Linux/UNIX \
  --start-time "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --region REGION
```

### AWS permissions note

S3 has encrypted new uploads by default, but a bucket using a customer-managed KMS key
also needs narrowly scoped KMS permissions. The sample policy intentionally omits list
and delete. The runner knows exact object keys and needs only get/create behavior.

## Google Batch

### Prerequisites

- Artifact Registry image pinned by digest.
- Batch and Compute Engine APIs enabled.
- regional GPU quota and G2/L4 availability.
- private, versioned GCS bucket.
- worker service account with the custom permissions in
  `cloud/gcp/storage-role.yaml` on the job prefix, plus Artifact Registry read access
  and logging permissions as required by the project setup.
- submitter with Batch Job Editor and Service Account User.

Render and submit the mandatory physical acceptance gate before uploading a real
search bundle. It runs exactly one non-retrying Standard L4 task and succeeds only
when the image's host vectors, planted GPU match, GPU negative, CPU negative, receipt
audits, and CPU/GPU counters all pass:

```bash
cloud/gcp/render_acceptance_job.py \
  --image REGION-docker.pkg.dev/PROJECT/REPOSITORY/puzzlegpu@sha256:DIGEST \
  --service-account puzzlegpu-worker@PROJECT.iam.gserviceaccount.com \
  --output work/gcp-acceptance.json

cloud/gcp/submit.sh ACCEPTANCE_JOB REGION PROJECT_ID work/gcp-acceptance.json
```

Require a successful task and the `ACCEPTANCE OK` log line. Preserve that log with the
image digest in the preflight record. Do not reuse acceptance evidence after rebuilding
or retagging the image.

Upload the bundle and render a G2 Spot job:

```bash
gcloud storage cp job.puzzlegpu.zip \
  gs://PRIVATE_BUCKET/jobs/JOB_ID/job.puzzlegpu.zip

cloud/gcp/render_job.py \
  --image REGION-docker.pkg.dev/PROJECT/REPOSITORY/puzzlegpu@sha256:DIGEST \
  --bundle-uri gs://PRIVATE_BUCKET/jobs/JOB_ID/job.puzzlegpu.zip \
  --bundle-sha256 BUNDLE_SHA256 \
  --receipts-uri gs://PRIVATE_BUCKET/jobs/JOB_ID/receipts/ \
  --service-account puzzlegpu-worker@PROJECT.iam.gserviceaccount.com \
  --plan-index work/plan/index.json \
  --tasks WORKER_COUNT \
  --machine-type g2-standard-4 \
  --provisioning-model SPOT \
  --output work/gcp-job.json

cloud/gcp/submit.sh JOB_NAME REGION PROJECT_ID work/gcp-job.json
```

Google supplies both task index and task count. `g2-standard-4` implies one L4, so the
job does not separately specify an accelerator type. The v1 renderer deliberately
accepts only this one-GPU shape and emits `taskCountPerNode: 1`: every task addresses
CUDA device 0, so co-locating tasks or silently selecting a CPU-only/multi-GPU VM would
be incorrect or wasteful. Extend the renderer and physical acceptance matrix before
using N1-attached GPUs or another accelerator-optimized family.

The worker count defaults to one as a cost-safe canary. When `--plan-index` is supplied,
that count cannot exceed the number of shards. It is safe to request fewer workers than
shards because modulo partitioning gives each worker multiple shards. Requesting more
workers would start paid GPU VMs that have no assigned work and is therefore rejected.
Google Batch limits are also checked before the job JSON is written.

Keep the Batch job and VM resources in the same region. Google changed allowed-location
behavior for new projects in July 2026, so do not use an out-of-region zone workaround.

### Google Storage role binding

`cloud/gcp/storage-role.yaml` defines the minimal `storage.objects.get` and
`storage.objects.create` permissions, but a custom role definition does not scope a
binding by itself. Enable uniform bucket-level access and bind the role with an IAM
Condition that permits the exact bundle object and the receipt prefix only. The
condition should be equivalent to:

```text
resource.name ==
  "projects/_/buckets/BUCKET/objects/jobs/JOB_ID/job.puzzlegpu.zip" ||
resource.name.startsWith(
  "projects/_/buckets/BUCKET/objects/jobs/JOB_ID/receipts/")
```

Do not grant a project-wide Storage role to the worker. The receipt prefix can contain
a recovered mnemonic, so also enable public-access prevention and keep the job-specific
service account free of inherited broad object access.

## Retrieve and audit either provider

```bash
puzzlegpu sync-receipts manifest.json \
  --plan plan \
  --receipts-uri s3://PRIVATE_BUCKET/jobs/JOB_ID/receipts/ \
  --output final-receipts

puzzlegpu audit manifest.json --plan plan --receipts final-receipts
```

Replace `s3://` with `gs://` for Google. Missing receipts are reported, not treated as
negative coverage.

## Kubernetes

`cloud/kubernetes/indexed-job.yaml` uses a stable Indexed Job and the completion-index
annotation to populate the neutral worker index. Replace the image, bundle, receipt
URIs, count in three places, and service account. The cluster must have NVIDIA device
support through its managed integration, NVIDIA GPU Operator, or Container Toolkit/CDI.

Use workload identity to map the pod service account to S3 or GCS permissions. Do not
mount static cloud keys. The sample pod is non-root, drops Linux capabilities, disables
privilege escalation, and requests one whole GPU.

Kubernetes adds operational flexibility but is not the simplest choice for a one-off
run unless a GPU cluster already exists.

## Slurm / Apptainer

`cloud/slurm/puzzlegpu.sbatch` maps the Slurm array index/count into neutral worker
variables and runs the same OCI-derived image with `apptainer --nv`. Export the bundle,
receipt, and image environment variables, adjust the array range, and submit with
`sbatch`.

## Generic rented NVIDIA host

Any Linux host with a compatible driver and NVIDIA Container Toolkit can run:

```bash
docker run --rm --gpus all IMAGE_BY_DIGEST doctor
docker run --rm --gpus all \
  -v "$PWD/work:/work" \
  IMAGE_BY_DIGEST \
  run-cuda /work/manifest.json \
  --plan /work/plan \
  --receipts /work/receipts \
  --success-on-no-match
```

Podman/CDI can expose devices as `--device nvidia.com/gpu=all`. Provider-specific
marketplaces may be cheaper than hyperscalers, but assess operator trust: a found
mnemonic exists in GPU and host memory and in the receipt. Use a fresh instance,
private encrypted output, no shared notebook, and destroy storage after secure sweep.

## Choosing AWS versus Google

Choose the first provider where all of these are true:

1. accepted image digest runs on the exact GPU/driver profile;
2. required quota is already granted;
3. the GPU is actually available in the intended region;
4. measured dollars per billion orders is favorable;
5. receipt IAM and private networking are simple enough to audit;
6. interruption rate still makes the desired deadline plausible.

For this small-memory workload, benchmark one L4-class host first. Add more identical
workers for wall time. Move to premium accelerators only when measured throughput per
dollar or a hard deadline justifies them.
