FROM python:3.13-slim
RUN pip install --no-cache-dir mlflow==3.10.0 prefect==3.4.25 scikit-learn==1.9.1 joblib==1.6.0 numpy==2.5.5 scipy==1.18.1 threadpoolctl==3.8.0 && pip check
RUN pip install --no-cache-dir 'filelock>=3.16,<4' && pip check
WORKDIR /workspace
