FROM python:3.12-slim
COPY requirements.txt /opt/
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi && pip install --no-cache-dir --only-binary=:all: -r /opt/requirements.txt
COPY --chmod=444 entry.py /opt/
USER 65532:65532
WORKDIR /tmp
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp", "python", "-I", "-B", "-u", "/opt/entry.py"]
