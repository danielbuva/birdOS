FROM ubuntu@sha256:4fbb8e6a8395de5a7550b33509421a2bafbc0aab6c06ba2cef9ebffbc7092d90
# Bootstrap TLS from the signed, immutable release pocket.
RUN set -eux; \
    echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] http://ports.ubuntu.com/ubuntu-ports noble main" >/etc/apt/sources.list; \
    rm /etc/apt/sources.list.d/ubuntu.sources; \
    apt-get update --error-on=any; \
    export DEBIAN_FRONTEND=noninteractive; \
    apt-get install -y --no-install-recommends ca-certificates; \
    > /etc/apt/sources.list; \
    for suite in noble noble-updates noble-security; do \
        echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/20261213T000000Z/ $suite main universe" >>/etc/apt/sources.list; \
    done; \
    apt-get update --error-on=any; \
    apt-get install -y --no-install-recommends build-essential bc bison flex git wget ca-certificates \
        curl python3 rsync patch unzip xz-utils file cpio gawk perl gzip tar findutils libncurses-dev \
        locales gnupg libssl-dev zstd bzip2; \
    rm -rf /var/lib/apt/lists/*
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC
RUN mkdir /work && chown ubuntu:ubuntu /work
WORKDIR /work
USER ubuntu
