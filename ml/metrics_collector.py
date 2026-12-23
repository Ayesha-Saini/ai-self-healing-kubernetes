
import requests
import pandas as pd
import time
from pathlib import Path
from datetime import datetime, timezone

PROMETHEUS_URL = "http://localhost:9090"
OUTPUT_FILE = Path("ml/kubernetes_metrics.csv")

QUERIES = {
    "cpu_usage_cores": """
        sum by (pod) (
            rate(container_cpu_usage_seconds_total{
                namespace="default",
                pod=~"self-healing-app-.*",
                container="self-healing-app"
            }[5m])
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

    if result.get("status") != "success":
        raise RuntimeError(f"Prometheus query failed: {result}")

    return result["data"]["result"]


def collect_metrics():
    timestamp = datetime.now(timezone.utc).isoformat()
    rows = {}

    for metric_name, query in QUERIES.items():
        results = query_prometheus(query)

        for item in results:
            pod = item["metric"].get("pod", "cluster")
            value = float(item["value"][1])

            if pod not in rows:
                rows[pod] = {
                    "timestamp": timestamp,
                    "pod": pod
                }

            rows[pod][metric_name] = value

    return list(rows.values())


def main():
    print("Starting Kubernetes metrics collection...")

    while True:
        try:
            metrics = collect_metrics()

            if metrics:
                df = pd.DataFrame(metrics)

                df.to_csv(
                    OUTPUT_FILE,
                    mode="a",
                    header=not OUTPUT_FILE.exists(),
                    index=False
                )

                print(f"Collected metrics for {len(metrics)} pods.")

            else:
                print("No application metrics returned.")

        except Exception as error:
            print(f"Collection error: {error}")

        time.sleep(15)


if __name__ == "__main__":
    main()
