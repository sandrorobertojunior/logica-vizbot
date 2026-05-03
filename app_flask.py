"""
app_flask.py

Uso:
    pip install flask joblib
    python app_flask.py
"""

from __future__ import annotations

import csv
import os
import time
from pathlib import Path

import joblib
from flask import Flask, jsonify, request, send_from_directory

try:
    import psutil
except ImportError:  # pragma: no cover - optional dependency
    psutil = None

MODEL_PATH = Path("vizbot_linear_svc_model.joblib")
METRICS_CSV_PATH = Path("metrics_predictions.csv")
APP_START = time.time()

app = Flask(__name__, static_folder=".", static_url_path="")


def load_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Modelo nao encontrado: {MODEL_PATH}. Rode train_linear_svc_vizbot.py primeiro."
        )
    return joblib.load(MODEL_PATH)


model = load_model()


def get_process_metrics():
    metrics = {
        "psutil_available": psutil is not None,
        "rss_mb": None,
        "vms_mb": None,
        "cpu_percent": None,
    }

    if psutil is None:
        return metrics

    process = psutil.Process(os.getpid())
    mem = process.memory_info()
    metrics["rss_mb"] = mem.rss / (1024 * 1024)
    metrics["vms_mb"] = mem.vms / (1024 * 1024)
    metrics["cpu_percent"] = process.cpu_percent(interval=0.0)
    return metrics


def append_metrics_row(row):
    file_exists = METRICS_CSV_PATH.exists()
    METRICS_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = list(row.keys())
    with METRICS_CSV_PATH.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


@app.get("/")
def index():
    return send_from_directory(".", "index.html")


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/predict")
def predict():
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text", "")).strip()
    if not text:
        return ("Texto vazio", 400)

    start = time.perf_counter()
    cpu_start = time.process_time()
    label = model.predict([text])[0]
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    cpu_ms = (time.process_time() - cpu_start) * 1000.0

    perf = get_process_metrics()

    append_metrics_row(
        {
            "timestamp": time.time(),
            "text_len": len(text),
            "label": label,
            "elapsed_ms": elapsed_ms,
            "cpu_ms": cpu_ms,
            "rss_mb": perf.get("rss_mb"),
            "vms_mb": perf.get("vms_mb"),
            "cpu_percent": perf.get("cpu_percent"),
            "psutil_available": perf.get("psutil_available"),
        }
    )

    return jsonify(
        {
            "label": label,
            "elapsed_ms": elapsed_ms,
            "cpu_ms": cpu_ms,
            "process": perf,
        }
    )


@app.get("/metrics")
def metrics():
    model_bytes = MODEL_PATH.stat().st_size if MODEL_PATH.exists() else None
    perf = get_process_metrics()

    return jsonify(
        {
            "uptime_s": time.time() - APP_START,
            "model_path": str(MODEL_PATH),
            "model_bytes": model_bytes,
            "process": perf,
        }
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
