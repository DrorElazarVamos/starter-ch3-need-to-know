FROM docker.io/library/python:3.12-slim
WORKDIR /app
COPY payments/payments.py payments/retail_tools.py ./
COPY harness/observer.py ./observer.py
ENV AGENT=payments
EXPOSE 8080
CMD ["python", "payments.py"]
