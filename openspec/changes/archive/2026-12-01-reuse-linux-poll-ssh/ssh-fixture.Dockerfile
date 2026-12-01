FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends openssh-server \
    && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_*

WORKDIR /build
COPY README.md pyproject.toml ./
COPY wattline/ wattline/
RUN python -m pip install --no-cache-dir .

WORKDIR /wattline
