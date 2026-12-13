import time, threading
import numpy as np
from collections import OrderedDict, defaultdict, deque
from itertools import islice
from xgboost import XGBClassifier
from river.drift import ADWIN

class Tracker:
    def __init__(self):
        self.last, self.first = {}, {}
        self.cnt = defaultdict(int)
        self.recent = defaultdict(deque)
    def features(self, k, i, ts, size):
        q = self.recent[k]
        while q and q[0] < i - 1000: q.popleft()
        c = self.cnt[k]
        age = ts - self.first.get(k, ts)
        return [i - self.last.get(k, i - 10**6), c, size, len(q), age, age / c if c else 0]
    def update(self, k, i, ts):
        self.last[k] = i; self.first.setdefault(k, ts)
        self.cnt[k] += 1; self.recent[k].append(i)

class CacheManager:
    # policies: lru | gdsf | ml | ml_cost | adaptive
    def __init__(self, r, capacity_bytes=100_000, policy="lru", model_path="ml/cache_model.json"):
        self.r = r
        self.model = XGBClassifier(); self.model.load_model(model_path)
        self.lock = threading.Lock()
        self.reset(policy, capacity_bytes)

    def reset(self, policy, capacity_bytes):
        for k in getattr(self, "meta", {}): self.r.delete(k)
        self.policy, self.capacity = policy, capacity_bytes
        self.active = "ml_cost" if policy == "adaptive" else policy
        self.meta = OrderedDict()
        self.cost, self.size_of = {}, {}
        self.used = self.i = self.hits = self.misses = self.evictions = 0
        self.miss_cost = 0.0
        self.tr = Tracker()
        self.L, self.H = 0.0, {}
        self.adwin = ADWIN(delta=0.002)
        self.errors = deque(maxlen=500)
        self.pending, self.open = deque(), defaultdict(list)
        self.since_switch, self.events = 0, []

    def _log(self, msg):
        self.events.append({"time": time.strftime("%H:%M:%S"), "request": self.i, "event": msg})
        self.events = self.events[-50:]

    def _learn(self, y, p):
        err = (y - p) ** 2
        self.errors.append(err); self.adwin.update(err); self.since_switch += 1
        if self.policy != "adaptive": return
        brier = float(np.mean(self.errors))
        if self.active == "ml_cost" and self.adwin.drift_detected and brier > 0.22 and self.since_switch > 200:
            self.active, self.since_switch = "gdsf", 0
            self._log(f"Drift detected (error {brier:.3f}) -> switched to GDSF")
        elif self.active == "gdsf" and self.since_switch > 500 and brier < 0.18:
            self.active, self.since_switch = "ml_cost", 0
            self._log(f"Model reliable again (error {brier:.3f}) -> back to ML")

    def _monitor(self, k):
        while self.pending and self.pending[0][0] < self.i - 1000:
            e = self.pending.popleft()
            if not e[3]: e[3] = True; self._learn(0, e[2])
        for e in self.open.pop(k, []):
            if not e[3]: e[3] = True; self._learn(1, e[2])
        f = np.array([self.tr.features(k, self.i, time.time(), self.size_of.get(k, 500))], dtype=float)
        p = float(self.model.predict_proba(f)[0, 1])
        e = [self.i, k, p, False]; self.pending.append(e); self.open[k].append(e)

    def _gdsf_update(self, k):
        self.H[k] = self.L + self.tr.cnt[k] * self.cost.get(k, 1) / max(self.meta[k], 1)

    def get(self, key):
        with self.lock:
            self.i += 1
            self._monitor(key)
            val = self.r.get(key) if key in self.meta else None
            self.tr.update(key, self.i, time.time())
            if val is not None:
                self.hits += 1; self.meta.move_to_end(key); self._gdsf_update(key)
            else:
                self.misses += 1
            return val

    def put(self, key, value, cost_ms):
        with self.lock:
            self.miss_cost += cost_ms; self.cost[key] = cost_ms
            size = len(value.encode()); self.size_of[key] = size
            if size > self.capacity: return
            while self.used + size > self.capacity: self._evict()
            self.r.set(key, value); self.meta[key] = size; self.used += size
            self._gdsf_update(key)

    def _predict(self, keys):
        f = np.array([self.tr.features(k, self.i, time.time(), self.meta[k]) for k in keys], dtype=float)
        return self.model.predict_proba(f)[:, 1], f[:, 2]

    def _evict(self):
        pol = self.active
        if pol == "lru":
            victim = next(iter(self.meta))
        elif pol == "gdsf":
            victim = min(self.meta, key=lambda k: self.H.get(k, 0))
            self.L = self.H.get(victim, 0)
        else:
            cands = list(islice(self.meta, 32))
            p, size = self._predict(cands)
            if pol == "ml_cost":
                p = p * np.array([self.cost.get(c, 1) for c in cands])
            victim = cands[int(np.argmin(p / size))]
        self.used -= self.meta.pop(victim); self.H.pop(victim, None)
        self.r.delete(victim); self.evictions += 1

    def stats(self):
        total = self.hits + self.misses
        return {"policy": self.policy, "active_policy": self.active,
                "capacity_bytes": self.capacity, "used_bytes": self.used, "objects": len(self.meta),
                "requests": total, "hits": self.hits, "misses": self.misses,
                "hit_ratio": round(self.hits / total, 4) if total else 0,
                "evictions": self.evictions, "total_miss_cost_ms": round(self.miss_cost, 1),
                "model_error": round(float(np.mean(self.errors)), 4) if self.errors else None}

    def drift_status(self):
        return {"policy": self.policy, "active_policy": self.active,
                "model_error": round(float(np.mean(self.errors)), 4) if self.errors else None,
                "events": self.events}

    def objects(self, limit=50):
        with self.lock:
            keys = list(islice(self.meta, limit))
            if not keys: return []
            p, _ = self._predict(keys)
            return [{"key": k, "size": self.meta[k], "cost_ms": round(self.cost.get(k, 0), 2),
                     "reuse_probability": round(float(pi), 3)} for k, pi in zip(keys, p)]