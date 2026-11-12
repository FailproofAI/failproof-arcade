# arcade-unciv: arcade-runner + a JRE + the patched headless Unciv build (third_party/unciv-bridge).
# Build context = a directory holding Unciv.jar (built by third_party/unciv-bridge/build.sh).
FROM arcade-runner
USER root
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends openjdk-17-jre-headless \
 && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /opt/unciv && chown arcade /opt/unciv
COPY --chown=arcade Unciv.jar /opt/unciv/Unciv.jar
COPY --chown=arcade assets /opt/unciv/assets
USER arcade
ENV UNCIV_JAR=/opt/unciv/Unciv.jar
