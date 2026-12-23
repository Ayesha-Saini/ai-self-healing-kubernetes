
import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
import joblib
from pathlib import Path

DATA_FILE = Path("ml/kubernetes_metrics.csv")
MODEL_FILE = Path("ml/anomaly_model.pkl")
SCALER_FILE = Path("ml/scaler.pkl")
OUTPUT_FILE = Path("ml/anomaly_results.csv")

FEATURES = [
    "cpu_usage_cores",
    "memory_usage_bytes",
    "pod_restarts",
    "pod_running"
]


def main():
    print("Loading Kubernetes metrics...")

    df = pd.read_csv(DATA_FILE)

    # Remove rows with missing metric values
    df = df.dropna(subset=FEATURES).copy()

    if len(df) < 10:
        raise ValueError("Not enough records to train the model.")

    X = df[FEATURES].copy()

    # Convert memory bytes to MB
    X["memory_usage_bytes"] = X["memory_usage_bytes"] / (1024 * 1024)

    print(f"Training with {len(X)} records...")

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = IsolationForest(
        n_estimators=200,
        contamination=0.05,
        random_state=42
    )

    model.fit(X_scaled)

    # Predict anomalies: -1 = anomaly, 1 = normal
    df["anomaly_prediction"] = model.predict(X_scaled)
    df["anomaly_score"] = model.decision_function(X_scaled)
    df["status"] = np.where(
        df["anomaly_prediction"] == -1,
        "ANOMALY",
        "NORMAL"
    )

    joblib.dump(model, MODEL_FILE)
    joblib.dump(scaler, SCALER_FILE)

    df.to_csv(OUTPUT_FILE, index=False)

    print("\nModel training completed!")
    print("Total records:", len(df))
    print("Anomalies detected:", (df["status"] == "ANOMALY").sum())
    print("Normal records:", (df["status"] == "NORMAL").sum())
    print("\nResults saved to:", OUTPUT_FILE)
    print("Model saved to:", MODEL_FILE)
    print("Scaler saved to:", SCALER_FILE)

    print("\nLatest predictions:")
    print(df[["pod", "cpu_usage_cores", "status", "anomaly_score"]].tail(10).to_string(index=False))


if __name__ == "__main__":
    main()

