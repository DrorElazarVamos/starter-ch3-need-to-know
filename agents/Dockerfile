# Image for factory-built agents and broker solutions in ch3_experiment runs.
# The code is not copied in: the DAG mounts agents/ read-only at /ch3/agents,
# so each run uses exactly the files hashed into its manifest.
FROM docker.io/library/python:3.12-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
WORKDIR /ch3
