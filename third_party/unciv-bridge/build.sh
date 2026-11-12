#!/usr/bin/env bash
# third_party/unciv-bridge/build.sh <workdir> — clone Unciv at the pinned commit, apply unciv.patch, build the
# desktop jar, and build the arcade-unciv (agent runner) image.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/../.." && pwd)"; W=${1:-/tmp/unciv-build}
[ -d "$W/src" ] || git clone -q https://github.com/yairm210/Unciv.git "$W/src"
cd "$W/src" && git checkout -q "$(cat "$HERE/UPSTREAM_COMMIT")" && git apply "$HERE/unciv.patch"
docker run --rm --network host -e JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true" -v "$W/src:/src" -v unciv-gradle:/root/.gradle \
  -w /src eclipse-temurin:21-jdk ./gradlew --no-daemon -q desktop:dist
mkdir -p "$W/ctx" && cp "$W/src/desktop/build/libs/Unciv.jar" "$W/ctx/" && rm -rf "$W/ctx/assets" && cp -r "$W/src/android/assets" "$W/ctx/assets"
docker build -t arcade-unciv -f "$REPO/docker/unciv.Dockerfile" "$W/ctx"
