# arcade-pokemon-fp: arcade-pokemon + Foul Play (pmariglia/foul-play) as the opponent.
FROM rust:1.89-slim-bookworm AS fpbuild
ARG FP_COMMIT=8f541f80f91f960603673796559f796b10ccf0fb
RUN apt-get update -qq && apt-get install -y -qq python3 python3-venv python3-pip git build-essential >/dev/null
RUN git clone -q https://github.com/pmariglia/foul-play.git /foul-play && cd /foul-play && git checkout -q ${FP_COMMIT}
RUN python3 -m venv /v && . /v/bin/activate && pip install -q --upgrade pip==24.2 \
 && pip install -q --target /fp-packages -r /foul-play/requirements.txt
COPY foulplay-local-login.patch.py /tmp/p.py
RUN python3 /tmp/p.py /foul-play/fp/websocket_client.py

FROM arcade-pokemon
USER root
COPY --from=fpbuild /foul-play /opt/foul-play
COPY --from=fpbuild /fp-packages /opt/fp-packages
RUN chown -R arcade /opt/foul-play
USER arcade
ENV FP_PYTHONPATH=/opt/fp-packages FP_LOCAL_LOGIN=1
# Public damage calculator for the policy library (same calc players use on smogon.com).
USER root
RUN mkdir -p /opt/calc && cd /opt/calc && npm init -y >/dev/null && npm install --no-audit --no-fund @smogon/calc@0.12.0 2>&1 | tail -1 && chown -R arcade /opt/calc
USER arcade
