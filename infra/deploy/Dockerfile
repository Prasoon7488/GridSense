ARG MODEL_RUNTIME=ghcr.io/mlflow/mlflow:v3.10.0
FROM ${MODEL_RUNTIME}
WORKDIR /opt/gridsense
COPY serving.py prepare.py ./
ENV HOME=/tmp MLFLOW_TRACKING_URI=sqlite:////tmp/mlflow-local.db
USER 65534:65534
EXPOSE 8080
CMD ["uvicorn", "serving:app", "--host", "0.0.0.0", "--port", "8080"]
