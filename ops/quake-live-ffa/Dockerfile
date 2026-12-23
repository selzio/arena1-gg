FROM debian:bookworm-slim
RUN dpkg --add-architecture i386 && apt-get update && apt-get install -y --no-install-recommends ca-certificates curl libc6:i386 libgcc-s1:i386 libstdc++6:i386 libstdc++6 && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 steam \
    && mkdir -p /opt/steamcmd /srv/ql /opt/arena1 \
    && curl -fsSL https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz | tar xz -C /opt/steamcmd \
    && chown -R steam:steam /opt/steamcmd /srv/ql
COPY --chmod=0755 start.sh /opt/arena1/start.sh
USER steam
ENTRYPOINT ["/opt/arena1/start.sh"]
