
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
import os
import time

app = FastAPI(
    title="Self-Healing Kubernetes Demo",
    description="Application monitored by our AI-driven Kubernetes system",
    version="1.0.0"
)

START_TIME = time.time()
REQUEST_COUNT = 0


@app.get("/")
def home():
    return {
        "application": "AI Self-Healing Kubernetes",
        "status": "running",
        "version": "1.0.0"
    }
@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/ready")
def readiness():
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    uptime = time.time() - START_TIME

    return PlainTextResponse(
        f"# HELP app_uptime_seconds Application uptime\n"
        f"# TYPE app_uptime_seconds gauge\n"
        f"app_uptime_seconds {uptime}\n"
        f"# HELP app_requests_total Total requests\n"
        f"# TYPE app_requests_total counter\n"
        f"app_requests_total {REQUEST_COUNT}\n"
    )


@app.get("/work")
def work():
    global REQUEST_COUNT
    REQUEST_COUNT += 1

    return {
        "message": "Workload processed successfully",
        "total_requests": REQUEST_COUNT
    }


@app.get("/info")
def info():
    return {
        "hostname": os.getenv("HOSTNAME", "local"),
        "application": "self-healing-demo"
    }

@app.get("/stress")
def stress(seconds: int = 5):
    if seconds < 1 or seconds > 10:
        raise HTTPException(
            status_code=400,
            detail="Duration must be between 1 and 10 seconds"
        )

    end_time = time.perf_counter() + seconds
    iterations = 0

    while time.perf_counter() < end_time:
        iterations += 1

    return {
        "message": "CPU stress test completed",
        "duration_seconds": seconds,
        "iterations": iterations
    }
