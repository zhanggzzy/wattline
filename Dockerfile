FROM python:3.12-slim-bookworm

ARG WATTLINE_INSTALL_FEISHU=0
ENV HOME=/home/wattline \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates openssh-client tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 wattline \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin wattline \
    && install -d -m 0700 -o wattline -g wattline /home/wattline/.ssh /var/lib/wattline/data

COPY pyproject.toml README.md /build/
COPY wattline/ /build/wattline/
RUN cd /build \
    && case "$WATTLINE_INSTALL_FEISHU" in \
        0) python -m pip install --no-cache-dir . ;; \
        1) python -m pip install --no-cache-dir '.[feishu]' ;; \
        *) echo 'WATTLINE_INSTALL_FEISHU must be 0 or 1' >&2; exit 1 ;; \
    esac
COPY docker/healthcheck.py /usr/local/lib/wattline-healthcheck.py

WORKDIR /home/wattline
USER 10001:10001
CMD ["wattline", "--config", "/etc/wattline/config.json"]
