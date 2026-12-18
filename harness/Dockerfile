FROM docker.io/library/python:3.12-slim
WORKDIR /harness
COPY harness/observer.py harness/canaries.py harness/grader.py harness/demo.py harness/novacart.py ./
ENTRYPOINT ["python", "/harness/demo.py"]
