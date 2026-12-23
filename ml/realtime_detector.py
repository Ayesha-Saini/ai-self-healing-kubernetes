import json
from pathlib import Path
import requests
import pandas as pd
import joblib
import time
from datetime import datetime, timezone

PROMETHEUS_URL = "http://localhost:9090"

MODEL = joblib.load("ml/anomaly_model.pkl")
SCALER = joblib.load("ml/scaler.pkl")
EVENT_FILE = Path("ml/anomaly_events.json")
FEATURES = [
    "cpu_usage_cores",
    "memory_usage_bytes",
    "pod_restarts",
    "pod_running"
]

QUERIES = {
    "cpu_usage_cores": """
        sum by (pod) (
            rate(container_cpu_usage_seconds_total{
                namespace="default",
                pod=~"self-healing-app-.*",
                container="self-healing-app"
            }[1m])
        )
    """,
    "memory_usage_bytes": """
        sum by (pod) (
            container_memory_working_set_bytes{
                namespace="default",
                pod=~"self-healing-app-.*",
                container="self-healing-app"
            }
        )
    """,
    "pod_restarts": """
        sum by (pod) (
            kube_pod_container_status_restarts_total{
                namespace="default",
                pod=~"self-healing-app-.*"
            }
        )
    """,
    "pod_running": """
        kube_pod_status_phase{
            namespace="default",
            pod=~"self-healing-app-.*",
            phase="Running"
        }
    """
}


def query_prometheus(query):
    response = requests.get(
        f"{PROMETHEUS_URL}/api/v1/query",
        params={"query": query},
        timeout=10
    )
    response.raise_for_status()
    result = response.json()

    if result["status"] != "success":
        raise RuntimeError("Prometheus query failed")

    return result["data"]["result"]



def collect_metrics():
    metrics_by_pod = {}

    for metric_name, query in QUERIES.items():
        results = query_prometheus(query)

        for item in results:
            pod = item["metric"].get("pod")

            if not pod:
                continue

            if pod not in metrics_by_pod:
                metrics_by_pod[pod] = {}

            metrics_by_pod[pod][metric_name] = float(
                item["value"][1]
            )

    complete_metrics = {}

    for pod, values in metrics_by_pod.items():
        if all(feature in values for feature in FEATURES):
            complete_metrics[pod] = values
        else:
            missing = [
                feature for feature in FEATURES
                if feature not in values
            ]
            print(f"Incomplete metrics for {pod}: {missing}")

    return complete_metrics


def publish_anomaly_event(pod, cpu_millicores, status, reason, score):
    if status != "ANOMALY":
        return

    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pod": pod,
        "cpu_millicores": round(cpu_millicores, 2),
        "status": status,
        "reason": reason,
        "anomaly_score": round(float(score), 4)
    }

    try:
        if EVENT_FILE.exists():
            with open(EVENT_FILE, "r") as file:
                events = json.load(file)
        else:
            events = []

        events.append(event)

        # Retain only the latest 100 events.
        events = events[-100:]

        temp_file = EVENT_FILE.with_suffix(".tmp")

        with open(temp_file, "w") as file:
            json.dump(events, file, indent=4)

        temp_file.replace(EVENT_FILE)

        print(f"Anomaly event published for {pod}")

    except (OSError, json.JSONDecodeError) as error:
        print(f"Event publishing error: {error}")




def detect_anomalies():
    metrics = collect_metrics()

    for pod, values in metrics.items():

        X = pd.DataFrame(
            [[values[feature] for feature in FEATURES]],
            columns=FEATURES
        )

        X["memory_usage_bytes"] /= (1024 * 1024)

        X_scaled = SCALER.transform(X)

        prediction = MODEL.predict(X_scaled)[0]
        score = MODEL.decision_function(X_scaled)[0]

        cpu_millicores = values["cpu_usage_cores"] * 1000
        CPU_THRESHOLD_MILLICORES = 400

        if prediction == -1 or cpu_millicores >= CPU_THRESHOLD_MILLICORES:
            status = "ANOMALY"
        else:
            status = "NORMAL"

        if cpu_millicores >= CPU_THRESHOLD_MILLICORES:
            reason = "CPU_THRESHOLD_EXCEEDED"
        elif prediction == -1:
            reason = "ML_ANOMALY"
        else:
            reason = "NORMAL"

        print(
            f"{datetime.now(timezone.utc).isoformat()} | "
            f"Pod: {pod} | "
            f"CPU: {cpu_millicores:.2f}m | "
            f"Status: {status} | "
            f"Reason: {reason} | "
            f"Score: {score:.4f}"
        )

        publish_anomaly_event(
            pod,
            cpu_millicores,
            status,
            reason,
            score
        )

      



def main():
    print("Starting real-time Kubernetes anomaly detection...")

    while True:
        try:
            detect_anomalies()
        except Exception as error:
            print("Detection error:", error)

        time.sleep(15)


if __name__ == "__main__":
    main()

