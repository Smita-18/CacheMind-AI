import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import time, json, threading, redis
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from db import query_one
from cache_manager import CacheManager

app = FastAPI(title="CacheMind AI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

r = redis.from_url(os.getenv("REDIS_URL", "redis://127.0.0.1:6379"), decode_responses=True)
cm = CacheManager(r)

def cached_fetch(key, sql, params):
    val = cm.get(key)
    if val is not None:
        return {"source": "cache", "data": json.loads(val)}
    t = time.perf_counter()
    row = query_one(sql, params)
    ms = (time.perf_counter() - t) * 1000
    if row is None: raise HTTPException(404, "Not found")
    val = json.dumps(row, default=str)
    cm.put(key, val, ms)
    return {"source": "database", "db_ms": round(ms, 2), "data": json.loads(val)}

@app.get("/products/{pid}")
def product(pid: int):
    return cached_fetch(f"product:{pid}", "SELECT * FROM products WHERE id=%s", (pid,))

@app.get("/reports/{pid}")
def report(pid: int):
    sql = """SELECT p.id, p.name, COUNT(o.id) AS orders, COALESCE(SUM(o.quantity),0) AS units,
             COALESCE(SUM(o.quantity*p.price),0) AS revenue
             FROM products p LEFT JOIN orders o ON o.product_id=p.id
             WHERE p.id=%s GROUP BY p.id, p.name"""
    return cached_fetch(f"report:{pid}", sql, (pid,))

@app.get("/cache/stats")
def stats(): return cm.stats()

@app.get("/cache/objects")
def objects(): return cm.objects()

@app.get("/drift/status")
def drift_status(): return cm.drift_status()

class Config(BaseModel):
    policy: str = "lru"            # lru | gdsf | ml | ml_cost | adaptive
    capacity_bytes: int = 100_000

@app.post("/cache/config")
def config(c: Config):
    cm.reset(c.policy, c.capacity_bytes); return cm.stats()

@app.post("/cache/clear")
def clear():
    cm.reset(cm.policy, cm.capacity); return {"cleared": True}

# ---------- simulation ----------
sim_state = {"running": False, "done": 0, "total": 0}

class SimReq(BaseModel):
    requests: int = 3000
    drift: bool = True

def run_sim(n, drift):
    rng = np.random.default_rng()
    ids = np.clip(rng.zipf(1.2, n), 1, 5000)
    if drift: ids[n // 2:] += 5000
    sim_state.update(running=True, done=0, total=n)
    for k, pid in enumerate(ids, 1):
        try: product(int(pid))
        except Exception: pass
        sim_state["done"] = k
    sim_state["running"] = False

@app.post("/simulate")
def simulate(req: SimReq):
    if sim_state["running"]: return {"status": "already running"}
    threading.Thread(target=run_sim, args=(req.requests, req.drift), daemon=True).start()
    return {"status": "started"}

@app.get("/simulate/status")
def simulate_status(): return sim_state