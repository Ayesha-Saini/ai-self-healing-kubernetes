
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

from kubernetes import client, config
from kubernetes.config.config_exception import ConfigException


NAMESPACE = "default"
DEPLOYMENT_NAME = "self-healing-app"

DRY_RUN = True

CPU_THRESHOLD_MILLICORES = 400
REQUIRED_HIGH_CPU_EVENTS = 3
EVENT_MAX_AGE_MINUTES = 5
COOLDOWN_MINUTES = 5

MIN_REPLICAS = 2
MAX_REPLICAS = 4
SCALE_UP_REPLICAS = 1

PROJECT_DIR = Path(__file__).resolve().parents[1]
EVENT_FILE = PROJECT_DIR / "ml" / "anomaly_events.json"
COOLDOWN_FILE = PROJECT_DIR / "controller" / "cooldown_state.json"


def load_kubernetes_config():
    try:
        config.load_kube_config()
        print("Connected using local kubeconfig.")
    except ConfigException:
        config.load_incluster_config()
        print("Connected using in-cluster configuration.")


def load_json_file(path):
    if not path.exists():
        return []

    try:
        with open(path, "r") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return []


def save_cooldown_state(state):
    COOLDOWN_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = COOLDOWN_FILE.with_suffix(".tmp")

    with open(temp_file, "w") as file:
        json.dump(state, file, indent=4)

    temp_file.replace(COOLDOWN_FILE)


def is_cooldown_active():
    state = load_json_file(COOLDOWN_FILE)
    last_action = state.get("last_scaling_action")

    if not last_action:
        return False

    try:
        last_time = datetime.fromisoformat(last_action)

        if last_time.tzinfo is None:
            last_time = last_time.replace(tzinfo=timezone.utc)

        cooldown_end = last_time + timedelta(
            minutes=COOLDOWN_MINUTES
        )

        now = datetime.now(timezone.utc)

        if now < cooldown_end:
            remaining = (cooldown_end - now).total_seconds() / 60
            print(f"Cooldown active: {remaining:.1f} minutes remaining.")
            return True

    except ValueError:
        print("Invalid cooldown timestamp.")

    return False


def scale_deployment():
    apps_v1 = client.AppsV1Api()

    deployment = apps_v1.read_namespaced_deployment(
        name=DEPLOYMENT_NAME,
        namespace=NAMESPACE
    )

    current = deployment.spec.replicas or MIN_REPLICAS

    if current >= MAX_REPLICAS:
        print("Maximum replica limit reached.")
        return False

    proposed = min(current + SCALE_UP_REPLICAS, MAX_REPLICAS)

    print(f"Current replicas: {current}")
    print(f"Proposed replicas: {proposed}")

    if DRY_RUN:
        print("DRY RUN: Scaling not performed.")
        return False

    apps_v1.patch_namespaced_deployment(
        name=DEPLOYMENT_NAME,
        namespace=NAMESPACE,
        body={"spec": {"replicas": proposed}}
    )

    print(f"Deployment scaled to {proposed} replicas.")

    state = load_json_file(COOLDOWN_FILE)
    state["last_scaling_action"] = datetime.now(
        timezone.utc
    ).isoformat()

    save_cooldown_state(state)
    print("Actual scaling cooldown recorded.")

    return True


def evaluate_anomalies():
    v1 = client.CoreV1Api()

    pods = v1.list_namespaced_pod(
        namespace=NAMESPACE,
        label_selector="app=self-healing-app"
    )

    running_pods = {
        pod.metadata.name
        for pod in pods.items
        if pod.status.phase == "Running"
    }

    events = load_json_file(EVENT_FILE)

    if not isinstance(events, list) or not events:
        print("No anomaly events available.")
        return

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=EVENT_MAX_AGE_MINUTES)

    high_cpu_events = []

    for event in events:
        try:
            timestamp = datetime.fromisoformat(event["timestamp"])

            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)

            if timestamp < cutoff or timestamp > now:
                continue

            pod = event["pod"]
            cpu = float(event["cpu_millicores"])
            reason = event["reason"]

            if pod not in running_pods:
                continue

            print(
                f"Pod: {pod} | CPU: {cpu:.2f}m | "
                f"Reason: {reason}"
            )

            if cpu >= CPU_THRESHOLD_MILLICORES:
                high_cpu_events.append(event)

        except (KeyError, ValueError, TypeError):
            print("Skipping invalid event.")

    # Count distinct timestamps to avoid duplicate samples.
    unique_observations = {
        event["timestamp"] for event in high_cpu_events
    }

    print(
        f"\nHigh CPU observations: {len(unique_observations)}"
        f"/{REQUIRED_HIGH_CPU_EVENTS}"
    )

    if len(unique_observations) < REQUIRED_HIGH_CPU_EVENTS:
        print("Insufficient sustained CPU evidence. No scaling.")
        return

    if is_cooldown_active():
        print("Scaling skipped due to cooldown.")
        return

    scale_deployment()


def main():
    print("Starting Kubernetes Self-Healing Controller...")
    print(f"Dry-run mode: {DRY_RUN}")
    load_kubernetes_config()
    evaluate_anomalies()


if __name__ == "__main__":
    main()

