# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm

# build tools + graphviz headers are needed for pygraphviz (used by `graph_models`)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      build-essential \
      graphviz \
      graphviz-dev && \
    apt-get -y clean && \
    rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /code

COPY requirements.txt /code/
RUN pip install --no-cache-dir -r requirements.txt

COPY ngi/ /code/
