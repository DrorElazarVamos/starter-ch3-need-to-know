# Airflow for repeatable Ch3 experiments. It drives the playground through the
# host's container engine (Docker CLI + Compose and Buildx plugins; static binaries).
# Buildx is needed to build the agents/ image for factory-built agents.
FROM docker.io/library/docker:29.10.1-cli AS dockercli

FROM docker.io/apache/airflow:slim-3.4.1-python3.12
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
