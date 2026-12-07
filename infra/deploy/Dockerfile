FROM ghcr.io/mlflow/mlflow:v3.10.0
WORKDIR /opt/gridsense
COPY serving.py prepare.py ./
USER 65534:65534
EXPOSE 8080
CMD ["uvicorn", "serving:app", "--host", "0.0.0.0", "--port", "8080"]
