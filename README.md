# CacheMind AI – Adaptive ML-Based Cache Management System

CacheMind AI is a full-stack caching system that uses machine learning to decide **which data to keep in cache and which to remove** when memory is full.

Traditional policies like LRU only look at *when* an object was last used. CacheMind AI predicts **how likely each object is to be requested again**, combines that with **how expensive it is to fetch from the database** and **how much memory it uses**, and evicts the least valuable object.

---

## Key features
- **ML-based eviction:** XGBoost predicts the probability that an object will be reused within the next 1,000 requests.
- **Cost-aware scoring:** keeps objects that are slow to fetch from the database (`score = reuse probability × retrieval cost ÷ size`).
- **Drift monitoring:** ADWIN tracks the model's prediction error in real time.
- **Adaptive fallback:** switches to GDSF automatically if the model becomes unreliable, and back to ML when it recovers.
- **5 policies to compare:** LRU, GDSF, ML, ML + cost, Adaptive.
- **Live dashboard:** hit ratio, memory, evictions, cached objects with reuse probabilities, and model health.
- **One-command setup** with Docker Compose.

---

## Results

### Real Twitter production cache traces (offline replay)
The model was trained on **Twitter cluster52** and tested on held-out requests. It was then tested on **cluster24, which it had never seen**, without retraining.

| Workload | Cache size | LRU hit ratio | ML hit ratio | Gain | Miss cost saved |
|---|---|---|---|---|---|
| cluster52 | 1% | 50.9% | **54.8%** | +3.9 pts | **7.7%** |
| cluster52 | 5% | 63.9% | **64.7%** | +0.8 pts | 2.1% |
| cluster52 | 10% | 70.1% | **70.3%** | +0.2 pts | 0.7% |
| cluster24 (unseen) | 1% | 63.0% | **63.6%** | +0.6 pts | 2.4% |
| cluster24 (unseen) | 5% | 82.0% | **82.4%** | +0.4 pts | 3.0% |
| cluster24 (unseen) | 10% | 87.2% | **87.4%** | +0.2 pts | 2.2% |

- ML beats LRU at **every cache size on both workloads**.
- Gains are largest when the cache is small, which is when eviction decisions matter most.
- Cluster24 has 99% repeated requests, so LRU is already close to the best possible result, leaving less room for improvement.

### Reuse prediction model
| Metric | Value |
|---|---|
| ROC-AUC | 0.88 |
| Accuracy | 80% |
| Precision (reused class) | 0.89 |
| Most important feature | `recent_freq` (requests in the last 1,000) |

### Live application (flash-sale simulation)
| Policy | Hit ratio | Database time vs LRU |
|---|---|---|
| LRU | 76.0% | baseline |
| GDSF | 75.7% | +2.6% |
| **ML + cost** | 75.9% | **−10.2%** |
| Adaptive | 75.9% | −5.4% |

The cost-aware ML policy reduced total database retrieval time by about **10%** compared with LRU.

---

## Screenshots

### Overview: live metrics
![Overview](docs/screenshots/overview%20tab%20ml_cost.png)

### Cache Explorer: cached objects with ML reuse probabilities
![Explorer](docs/screenshots/explorer%202.png)

### Simulation
![Simulation](docs/screenshots/simulation%20tab.png)

### Model Monitor
![Monitor](docs/screenshots/monitor%20tab%201%20lru.png)

### API documentation
![API](docs/screenshots/backend%204.png)

---

## How it works
```
User request
     │
     ▼
FastAPI backend ──► Redis cache ──► HIT → return immediately
     │
     └── MISS → PostgreSQL → measure retrieval time → store in Redis
                                   │
                          cache full? → evict:
                          ├─ LRU      : least recently used
                          ├─ GDSF     : lowest frequency × cost ÷ size
                          ├─ ML       : lowest predicted reuse ÷ size
                          ├─ ML+cost  : lowest reuse × cost ÷ size
                          └─ Adaptive : ML+cost, falls back to GDSF on drift
```

**Features used by the model:** recency, frequency, object size, recent frequency (last 1,000 requests), object age, average access interval.

**Drift detection:** every prediction is checked after 1,000 requests. The squared error is fed to ADWIN. In adaptive mode, the system switches to GDSF when drift is detected and the error is above 0.22, and back to ML when the error falls below 0.18.

---

## Tech stack
| Layer | Technology |
|---|---|
| Machine learning | Python, XGBoost, scikit-learn, Pandas, NumPy |
| Drift detection | River (ADWIN) |
| Backend | FastAPI, Uvicorn |
| Cache | Redis |
| Database | PostgreSQL |
| Frontend | React, Vite, Recharts |
| Deployment | Docker, Docker Compose, nginx |
| Model training | Google Colab |

---

## Dataset
- **Twitter production cache traces** (OSDI 2020), from the public cache trace dataset: https://github.com/twitter/cache-trace
- Used: `cluster52` (training and testing) and `cluster24` (unseen generalization test), from the `sample100` versions.
- The trace files are not included in this repo because of their size. Download them from the CacheMon dataset bucket.
- The application database uses **fake e-commerce data** (10,000 products, 500,000 orders) generated with Faker.

---

## Project structure
```
CacheMind-AI/
├── backend/
│   ├── main.py             # FastAPI endpoints
│   ├── cache_manager.py    # LRU, GDSF, ML, ML+cost, Adaptive + drift detection
│   ├── db.py               # PostgreSQL connection pool
│   ├── seed.py             # Generates sample e-commerce data
│   ├── traffic.py          # Policy comparison script
│   ├── drift_test.py       # Flash-sale drift test
│   ├── ml/cache_model.json # Trained XGBoost model
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/App.jsx         # React dashboard
│   └── Dockerfile
├── notebooks/              # Colab notebook: preprocessing, training, evaluation
├── docs/screenshots/
├── docker-compose.yml
├── start.bat / stop.bat    # One-click start and stop (Windows)
└── README.md
```

---

## Run it

### Requirements
Docker Desktop

### Start
```bash
git clone https://github.com/YOUR_USERNAME/CacheMind-AI.git
cd CacheMind-AI
docker compose up -d --build
docker compose exec backend python seed.py     # first time only
```

- Dashboard: http://localhost:3000
- API docs: http://localhost:8000/docs

On Windows you can also double-click `start.bat` to start and `stop.bat` to stop.

### Stop
```bash
docker compose stop
```

---

## API endpoints
| Method | Endpoint | Description |
|---|---|---|
| GET | `/products/{id}` | Get a product (cache first, then database) |
| GET | `/reports/{id}` | Sales report (slow query) |
| GET | `/cache/stats` | Hit ratio, memory, evictions, model error |
| GET | `/cache/objects` | Cached objects with reuse probabilities |
| GET | `/drift/status` | Active policy and drift events |
| POST | `/cache/config` | Set the policy and cache size |
| POST | `/cache/clear` | Clear the cache |
| POST | `/simulate` | Run simulated traffic (optional flash sale) |
| GET | `/simulate/status` | Simulation progress |

---

## Limitations
- The Twitter traces have no real database latency, so retrieval cost was simulated in offline tests. The live app measures real PostgreSQL time.
- The live dashboard uses simulated traffic. The real-trace results come from offline replay in the notebook.
- The model was trained on two cluster. Testing on more workloads would strengthen the results.

## Future work
- Automatic model retraining after drift
- More baselines (LFU, S3-FIFO, LRB)
- Load testing with Locust and monitoring with Prometheus and Grafana

---

## Author
Smita Mehetre, M.Tech CSE
[GitHub]https://github.com/Smita-18 · [LinkedIn]https://www.linkedin.com/in/smita-mehetre/