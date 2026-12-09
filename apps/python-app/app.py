import concurrent.futures
import logging
import math
import os
import socket
import sys
import time

import requests
from flask import Flask, jsonify, request

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", stream=sys.stdout)
logger = logging.getLogger("python-app")

APP_VERSION = os.environ.get("APP_VERSION", "2.0")
APP_MESSAGE = os.environ.get("APP_MESSAGE", "Hello from Python! This is version 2.0!!!")

app = Flask(__name__)


def count_primes(seconds: float) -> tuple[int, float]:
    """Count primes for up to `seconds` and return (count, elapsed_seconds)."""
    start = time.perf_counter()
    deadline = start + seconds
    primes, n = 0, 2
    while time.perf_counter() < deadline:
        limit = math.isqrt(n)
        if all(n % d != 0 for d in range(2, limit + 1)):
            primes += 1
        n += 1
    return primes, round(time.perf_counter() - start, 2)


@app.get("/api/message")
def message():
    return jsonify({"message": APP_MESSAGE, "application": "Kubernetes homework"}), 200


@app.get("/api/info")
def info():
    return jsonify({"hostname": socket.gethostname(), "version": APP_VERSION}), 200


@app.get("/api/compute")
def compute():
    raw = request.args.get("seconds", "5")
    try:
        seconds = float(raw)
    except ValueError:
        return jsonify({"error": "invalid seconds"}), 400
    if not math.isfinite(seconds):
        return jsonify({"error": "invalid seconds"}), 400

    duration = max(0.0, min(seconds, 15.0))
    result, elapsed = count_primes(duration)
    return jsonify({
        "hostname": socket.gethostname(),
        "execution_time": elapsed,
        "calculation": "prime numbers",
        "result": result,
    }), 200


@app.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


def run_load_generator() -> None:
    """Send batches of concurrent /api/compute requests configured via environment variables."""
    try:
        backend_url = os.environ["BACKEND_URL"].rstrip("/")
        interval = float(os.environ["REQUEST_INTERVAL"])
        duration = float(os.environ["COMPUTE_DURATION"])
        concurrency = int(os.environ["CONCURRENT_REQUESTS"])
    except (KeyError, ValueError) as exc:
        logger.error("Invalid or missing load-generator config: %s", exc)
        sys.exit(1)

    target = f"{backend_url}/api/compute"
    logger.info("Load generator started: url=%s interval=%ss duration=%ss concurrency=%d", target, interval, duration, concurrency)

    def send_one():
        try:
            r = requests.get(target, params={"seconds": duration}, timeout=duration + 15.0)
            logger.info("HTTP %d %s", r.status_code, r.text.strip())
        except requests.RequestException as exc:
            logger.error("Request error: %s", exc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        while True:
            futures = [pool.submit(send_one) for _ in range(concurrency)]
            concurrent.futures.wait(futures)
            time.sleep(interval)


if __name__ == "__main__":
    mode = os.environ.get("APP_MODE", "server")
    if mode == "server":
        app.run(host="0.0.0.0", port=5000)
    elif mode == "load-generator":
        run_load_generator()
    else:
        logger.error("Invalid APP_MODE=%r", mode)
        sys.exit(1)
