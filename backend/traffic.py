import requests, numpy as np, time

API = "http://127.0.0.1:8000"          # faster than "localhost" on Windows
s = requests.Session()                  # reuses one connection
N = 2000

rng = np.random.default_rng(42)
ids = np.clip(rng.zipf(1.2, N), 1, 10_000)
is_report = rng.random(N) < 0.2

for pol in ["lru", "ml", "ml_cost"]:
    s.post(f"{API}/cache/config", json={"policy": pol, "capacity_bytes": 100_000})
    t = time.time()
    for n, (pid, rep) in enumerate(zip(ids, is_report), 1):
        s.get(f"{API}/{'reports' if rep else 'products'}/{pid}")
        if n % 500 == 0:
            print(f"  {pol}: {n}/{N} done")
    print(pol, s.get(f"{API}/cache/stats").json(), f"({time.time()-t:.0f}s)")