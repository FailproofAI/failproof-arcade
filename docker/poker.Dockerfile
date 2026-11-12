# arcade-poker: the arcade runner + PokerTH 1.1.2 (Debian bookworm source, AGPL-3+) with the
# failproof-arcade bridge patch (third_party/pokerth-bridge): the agent takes the human seat of a
# real local PokerTH game; opponents are PokerTH's own computer players. Build context: repo root.
FROM debian:bookworm AS build
RUN sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/debian.sources \
 && apt-get update -qq && apt-get install -y -qq dpkg-dev >/dev/null && apt-get build-dep -y -qq pokerth >/dev/null \
 && mkdir /src && cd /src && apt-get source -qq pokerth 2>/dev/null
COPY third_party/pokerth-bridge/pokerth.patch /pokerth.patch
RUN cd /src/pokerth-1.1.2 && patch -p1 < /pokerth.patch \
 && QT_SELECT=qt5 qmake pokerth.pro >/dev/null && make -j"$(nproc)" >/dev/null 2>&1 && ls -la pokerth

FROM arcade-runner
USER root
# the stock package brings every runtime dependency; its binary is then replaced by the patched build
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends pokerth xvfb xdotool fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/pokerth-1.1.2/pokerth /usr/games/pokerth
USER arcade
