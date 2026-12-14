FROM bird-source:2025.02.20
USER root
RUN apt-get update --error-on=any && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        libelf-dev libgnutls28-dev uuid-dev kmod device-tree-compiler swig python3-dev \
        python3-setuptools python3-pyelftools python3-packaging python3-yaml lz4 && \
    rm -rf /var/lib/apt/lists/*
USER ubuntu
