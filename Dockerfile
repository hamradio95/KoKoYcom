FROM debian:bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-flask python3-numpy python3-pil \
    libhamlib-utils rtl-sdr alsa-utils multimon-ng direwolf ca-certificates \
    && pip3 install --break-system-packages websockets pymumble \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app/
EXPOSE 8090 8091 4532 1234
CMD ["bash", "/app/docker_entrypoint.sh"]
