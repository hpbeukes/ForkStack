FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY wsgi.py entrypoint.sh ./
RUN sed -i 's/\r$//' entrypoint.sh && chmod +x entrypoint.sh \
    && useradd -r -m -u 10001 forkstack
USER forkstack

ARG FORKSTACK_VERSION=dev
ENV FLASK_APP=wsgi.py FORKSTACK_VERSION=$FORKSTACK_VERSION
EXPOSE 8000
ENTRYPOINT ["./entrypoint.sh"]
