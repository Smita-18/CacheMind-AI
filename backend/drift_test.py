import requests, numpy as np

API = "http://127.0.0.1:8000"
s = requests.Session()
rng = np.random.default_rng(7)
before = np.clip(rng.zipf(1.2, 1500), 1, 5000)
after  = np.clip(rng.zipf(1.2, 1500), 1, 5000) + 5000
traffic = np.concatenate([before, after])

for pol in ["lru", "gdsf", "ml_cost", "adaptive"]:
    s.post(f"{API}/cache/config", json={"policy": pol, "capacity_bytes": 100_000})
    for pid in traffic:
        s.get(f"{API}/products/{pid}")
    st = s.get(f"{API}/cache/stats").json()
    print(f"{pol:9s} hit_ratio={st['hit_ratio']}  miss_cost={st['total_miss_cost_ms']}  model_error={st['model_error']}")

print("\nAdaptive events:", s.get(f"{API}/drift/status").json()["events"])