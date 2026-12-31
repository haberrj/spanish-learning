"""Small bounded check against the local staging server only."""

import concurrent.futures
import statistics
import time

import httpx


def probe(i):
    start = time.monotonic()
    with httpx.Client(
        base_url="http://127.0.0.1:8000", trust_env=False, timeout=5
    ) as client:
        client.get("/health/live").raise_for_status()
        client.get("/").raise_for_status()
    return time.monotonic() - start


with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    samples = list(pool.map(probe, range(40)))
print("p95 seconds", statistics.quantiles(samples, n=20)[-1])
