FROM python:3.13-slim
# Debian no longer gives ping its capability, and with the host network the NAS decides who may ping.
RUN apt-get update \
 && apt-get install -y --no-install-recommends iputils-ping libcap2-bin openssl \
 && setcap cap_net_raw+ep /usr/bin/ping \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY localwol ./localwol
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh && python -m compileall -q localwol
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data
VOLUME /data
HEALTHCHECK --interval=60s --timeout=5s --start-period=15s \
  CMD ["python", "-m", "localwol.healthcheck"]
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["python", "-m", "localwol"]
