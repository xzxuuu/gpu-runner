# Third-party notices

## Sally Vanity Generator CUDA subset

Selected host/device cryptographic headers are copied from:

- Repository: `https://github.com/SallyTools/Sally-Vanity-generator-cuda.git`
- Commit: `62999ae85e545fca958b43dc3fdccdc13b9e900d`
- Tree: `ff3bea1fa1685314c18192719411ba0021e6032e`
- License: MIT

The exact upstream license is retained at `native/vendor/sally/LICENSE`; file hashes
are recorded in `native/vendor/sally/UPSTREAM.json`. PuzzleGPU orchestration and CUDA
batch/enumeration code are separate project code.

## BIP39 English wordlist

`assets/bip39-english.txt` is the 2,048-word English list associated with BIP-0039 in
the Bitcoin BIPs repository. BIP-0039 states that it falls under the MIT License. The
file is locked to SHA-256:

`2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda`

## Python packages

- Coincurve 21.0.0: Apache-2.0 and MIT license classifiers; wraps libsecp256k1.
- PyCryptodome 3.23.0: BSD and public-domain components.
- Boto3 1.43.81, optional AWS extra: Apache-2.0.
- Google Cloud Storage 3.13.1, optional GCP extra: Apache-2.0.
- Development-only tools retain their respective upstream licenses.

Installed packages bring transitive dependencies. Produce and retain an environment
SBOM/license report for a published production image.

## NVIDIA CUDA and base container

The Docker build consumes NVIDIA CUDA container images and Ubuntu packages. They are
not redistributed as source in this repository and remain subject to their upstream
licenses and NVIDIA container/CUDA terms. Pin the selected image digests and preserve
their notices in any published derivative image.
