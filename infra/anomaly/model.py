"""MLflow models-from-code entry point for Suman's Random Forest V2 artifact."""
import joblib
import mlflow
import pandas as pd


class AnomalyRisk(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        self.model = joblib.load(context.artifacts["forest"])
        self.columns = list(self.model.feature_names_in_)
        self.positive = list(self.model.classes_).index(1)

    def predict(self, context, model_input, params=None):
        features = model_input.loc[:, self.columns].astype("float32")
        return self.model.predict_proba(features)[:, self.positive]


mlflow.models.set_model(AnomalyRisk())
