# arcade-pokemon: arcade-runner + a local, offline Pokémon Showdown server.
FROM arcade-runner
ARG PS_COMMIT=965a535ef892d13cd68cf75c076db26f9f32842a
USER root
RUN git clone -q https://github.com/smogon/pokemon-showdown.git /opt/showdown \
 && cd /opt/showdown && git checkout -q ${PS_COMMIT} \
 && npm install --omit=optional --no-audit --no-fund 2>&1 | tail -1 \
 && cp config/config-example.js config/config.js \
 && sed -i "s/^exports.repl = true;/exports.repl = false;/" config/config.js \
 && printf "\nexports.bindaddress = '127.0.0.1';\nexports.repl = false;\n" >> config/config.js \
 && node build >/dev/null 2>&1 || true \
 && chown -R arcade /opt/showdown
COPY --chown=arcade pokemon-server.sh /usr/local/bin/pokemon-server
RUN mkdir -p /home/arcade/.cache/uv && chown -R arcade /home/arcade/.cache
USER arcade
