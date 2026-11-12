# DOOM track: arcade-runner + a baked venv (vizdoom, agent SDK), so runs
# never `uv sync` against the shared repo lock. The repo is put on PYTHONPATH.
FROM arcade-runner
USER root
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libsdl2-2.0-0 libopenal1 \
 && rm -rf /var/lib/apt/lists/*
USER arcade
RUN uv venv -q /home/arcade/doom-venv && VIRTUAL_ENV=/home/arcade/doom-venv uv pip install -q \
      claude-agent-sdk failproofai-sdk vizdoom==1.3.2 numpy pillow
ENV PATH=/home/arcade/doom-venv/bin:$PATH PYTHONPATH=/arcade/repo
