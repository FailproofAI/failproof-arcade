# arcade-runner: one isolated machine — its own HOME, its own failproofai +
# failproofaid, isolated from the host's own failproofai setup.
FROM node:22-bookworm

RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends python3 python3-venv ca-certificates curl jq procps \
 && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9.7 /uv /uvx /usr/local/bin/

ARG FAILPROOFAI_VERSION=1.0.13
RUN npm install -g failproofai@${FAILPROOFAI_VERSION} 2>&1 | tail -2 && failproofai --version

RUN userdel -r node && useradd -m -u 1000 -s /bin/bash arcade
USER arcade
WORKDIR /arcade
ENV HOME=/home/arcade PATH=/home/arcade/.local/bin:$PATH \
    FAILPROOFAI_PACKAGE_ROOT=/usr/local/lib/node_modules/failproofai \
    FAILPROOFAI_WORKER_CMD="node /usr/local/lib/node_modules/failproofai/dist/worker.mjs"
COPY --chown=arcade entrypoint.sh /usr/local/bin/arcade-entrypoint
ENTRYPOINT ["/usr/local/bin/arcade-entrypoint"]
CMD ["bash"]
