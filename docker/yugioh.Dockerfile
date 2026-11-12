# arcade-yugioh: the arcade runner + WindBot Ignite (stock opponent and our bridged
# seat) + the EDOPro card database. The duel server (Multirole) runs as a sidecar,
# see docker/yugioh/up.sh. Build context: repo root.
FROM mcr.microsoft.com/dotnet/sdk:8.0 AS windbot
ARG WINDBOT_COMMIT=bffe6b62679c8b2fafea8f59740e03a132517da4
RUN git clone -q https://github.com/ProjectIgnis/windbot.git /src && cd /src && git checkout -q ${WINDBOT_COMMIT}
COPY third_party/windbot-bridge/ /bridge/
RUN cd /src && git apply /bridge/windbot.patch && cp /bridge/LlmBridge.cs ExecutorBase/Game/LlmBridge.cs \
 && cd net8 && dotnet publish WindBot.csproj -c Release -p:PublishAot=false -o /windbot 2>&1 | tail -3 \
 && cp -r /src/Decks /src/Dialogs /src/bots.json /windbot/

FROM alpine:3.20 AS carddb
ARG BABELCDB_COMMIT=0f17a0ce1e8980374ef577e076e20d11d6057ede
RUN apk add --no-cache git && git clone -q https://github.com/ProjectIgnis/BabelCDB.git /cdb && cd /cdb && git checkout -q ${BABELCDB_COMMIT}

FROM arcade-runner
USER root
COPY --from=mcr.microsoft.com/dotnet/runtime:8.0 /usr/share/dotnet /usr/share/dotnet
RUN ln -s /usr/share/dotnet/dotnet /usr/local/bin/dotnet && apt-get update -qq && apt-get install -y -qq --no-install-recommends sqlite3 && rm -rf /var/lib/apt/lists/*
COPY --from=windbot /windbot /opt/windbot
COPY --from=carddb /cdb/cards.cdb /opt/windbot/cards.cdb
RUN chown -R arcade /opt/windbot
USER arcade
ENV WINDBOT_DIR=/opt/windbot YGO_SERVER_HOST=multirole YGO_SERVER_PORT=7911 YGO_LOBBY_PORT=7922 YGO_VERSION=720937
