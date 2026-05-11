ARG ZIG_VERSION=0.16.0
ARG ZIG_SHA256=

FROM debian:bookworm-slim AS builder
ARG ZIG_VERSION
ARG ZIG_SHA256
ARG TARGETARCH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && if [ -z "$TARGETARCH" ]; then \
        TARGETARCH="$(dpkg --print-architecture 2>/dev/null || uname -m)"; \
       fi \
    && case "$TARGETARCH" in \
        amd64|x86_64)  ZIG_ARCH=x86_64 ;; \
        arm64|aarch64) ZIG_ARCH=aarch64 ;; \
        *) echo "unsupported TARGETARCH=$TARGETARCH" >&2; exit 1 ;; \
       esac \
    && curl -fsSL --retry 5 --retry-delay 2 --retry-connrefused \
        "https://ziglang.org/download/${ZIG_VERSION}/zig-${ZIG_ARCH}-linux-${ZIG_VERSION}.tar.xz" \
        -o /tmp/zig.tar.xz \
    && if [ -n "$ZIG_SHA256" ]; then \
        echo "${ZIG_SHA256}  /tmp/zig.tar.xz" | sha256sum -c -; \
       fi \
    && tar -xJf /tmp/zig.tar.xz -C /usr/local \
    && mv "/usr/local/zig-${ZIG_ARCH}-linux-${ZIG_VERSION}" /usr/local/zig \
    && ln -sf /usr/local/zig/zig /usr/local/bin/zig \
    && rm -f /tmp/zig.tar.xz

WORKDIR /build
COPY build.zig ./
COPY src ./src

RUN set -eu \
    && arch="${TARGETARCH:-$(dpkg --print-architecture 2>/dev/null || uname -m)}" \
    && case "$arch" in \
        amd64|x86_64) target="x86_64-linux"; cpu="x86_64" ;; \
        arm64|aarch64) target="aarch64-linux"; cpu="" ;; \
        *) echo "unsupported TARGETARCH=$arch" >&2; exit 1 ;; \
       esac \
    && if [ -n "$cpu" ]; then \
         zig build -Doptimize=ReleaseFast -Dtarget="$target" -Dcpu="$cpu"; \
       else \
         zig build -Doptimize=ReleaseFast -Dtarget="$target"; \
       fi

FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl procps \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir fastapi uvicorn psutil websockets starlette

COPY --from=builder /build/zig-out/bin/mtproto-proxy /usr/local/bin/mtproto-proxy
COPY src/ctl/dashboard_assets /opt/mtproto-proxy/monitor
COPY hack/docker-dashboard/entrypoint.py /usr/local/bin/mtproto-dockerdash
COPY hack/docker-dashboard/config.toml.example /usr/share/doc/mtproto-dockerdash/config.toml.example

RUN chmod 0755 /usr/local/bin/mtproto-proxy /usr/local/bin/mtproto-dockerdash \
    && mkdir -p /opt/mtproto-proxy /var/log/mtproto-proxy /run/mtproto-proxy

WORKDIR /opt/mtproto-proxy

ENV MTPROTO_CONFIG_PATH=/opt/mtproto-proxy/config.toml \
    MTPROTO_PROXY_LOG=/var/log/mtproto-proxy/proxy.log \
    MTPROTO_PROXY_PID=/run/mtproto-proxy/proxy.pid \
    MTPROTO_SUPERVISOR_PID=/run/mtproto-proxy/supervisor.pid \
    MTPROTO_DASHBOARD_CONTAINER=1

EXPOSE 9443 61208 9400

ENTRYPOINT ["python3", "/usr/local/bin/mtproto-dockerdash"]

