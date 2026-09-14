# CUDA 12.9 supports native Turing-through-Blackwell builds while retaining the
# CUDA 12 minor-version compatibility family. CUDA 13.3 can be selected by
# build argument on R580+ hosts. Pin resolved base-image digests in production;
# tags remain here so the compatibility profile is legible in source control.
ARG CUDA_VERSION=12.9.1
ARG UBUNTU_VERSION=24.04
ARG BUILD_IMAGE=nvidia/cuda:${CUDA_VERSION}-devel-ubuntu${UBUNTU_VERSION}
ARG RUNTIME_IMAGE=nvidia/cuda:${CUDA_VERSION}-runtime-ubuntu${UBUNTU_VERSION}
ARG CUDA_ARCHITECTURES=75;80;86;89;90;100;103;120;121
ARG PIP_VERSION=26.2.1

FROM ${BUILD_IMAGE} AS native-build
ARG CUDA_ARCHITECTURES
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      cmake ninja-build g++ \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY native /src/native
RUN cmake -S /src/native -B /build/native -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_CUDA_ARCHITECTURES="${CUDA_ARCHITECTURES}" \
    && cmake --build /build/native --parallel \
    && ctest --test-dir /build/native --output-on-failure

FROM ${RUNTIME_IMAGE}
ARG PIP_VERSION
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3 python3-venv ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/puzzlegpu
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY assets ./assets
COPY schemas ./schemas
COPY requirements ./requirements
COPY scripts ./scripts
COPY native/vendor ./native/vendor
COPY --from=native-build /build/native/puzzlegpu-cuda /usr/local/bin/puzzlegpu-cuda
RUN python3 -m venv /opt/puzzlegpu-venv \
    && /opt/puzzlegpu-venv/bin/pip install --no-cache-dir --upgrade "pip==${PIP_VERSION}" \
    && /opt/puzzlegpu-venv/bin/pip install --no-cache-dir \
      --constraint requirements/runtime.constraints.txt '.[cloud]' \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin puzzlegpu \
    && mkdir -p /work \
    && chown puzzlegpu:puzzlegpu /work
ENV PATH="/opt/puzzlegpu-venv/bin:${PATH}" \
    PUZZLEGPU_ROOT="/opt/puzzlegpu"
WORKDIR /work
USER puzzlegpu
ENTRYPOINT ["puzzlegpu"]
