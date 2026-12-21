"""Measure catalog and cart read latency with 20 concurrent simulated users.

python load_check.py http://edge 30
"""

import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

url, seconds = sys.argv[1].rstrip("/"), int(sys.argv[2])


def client(_):
    samples, errors = [], 0
    with httpx.Client(base_url=url, timeout=10) as c:
        token = c.post("/api/eval/token", json={}).raise_for_status().json()["token"]
        c.headers["Authorization"] = "Bearer " + token
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for path in ("/api/restaurants?query=dosa", "/api/cart"):
                start = time.monotonic()
                errors += not c.get(path).is_success
                samples.append(1000 * (time.monotonic() - start))
            time.sleep(0.1)
    return samples, errors


with ThreadPoolExecutor(20) as pool:
    results = list(pool.map(client, range(20)))
samples = sorted(x for r, _ in results for x in r)
p95 = samples[int(len(samples) * 0.95)]
failed = sum(e for _, e in results)
print(
    f"requests={len(samples)} errors={failed} "
    f"p50={statistics.median(samples):.0f}ms p95={p95:.0f}ms max={samples[-1]:.0f}ms"
)
raise SystemExit(int(failed > 0 or p95 >= 500))
