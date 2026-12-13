import { useEffect, useState } from "react";
import { LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer } from "recharts";
import "./App.css";

const API = "http://127.0.0.1:8000";
const POLICIES = ["lru", "gdsf", "ml", "ml_cost", "adaptive"];
const post = (url, body) =>
  fetch(API + url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function Card({ title, value }) {
  return <div className="card"><div className="card-title">{title}</div><div className="card-value">{value}</div></div>;
}

export default function App() {
  const [tab, setTab] = useState("overview");
  const [stats, setStats] = useState(null);
  const [history, setHistory] = useState([]);
  const [objects, setObjects] = useState([]);
  const [drift, setDrift] = useState(null);
  const [sim, setSim] = useState(null);
  const [policy, setPolicy] = useState("adaptive");
  const [capacity, setCapacity] = useState(100000);
  const [nReq, setNReq] = useState(3000);
  const [withDrift, setWithDrift] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const s = await (await fetch(API + "/cache/stats")).json();
        setStats(s);
        setHistory(h => [...h.slice(-59), { t: new Date().toLocaleTimeString(), hit: +(s.hit_ratio * 100).toFixed(1) }]);
        setDrift(await (await fetch(API + "/drift/status")).json());
        setSim(await (await fetch(API + "/simulate/status")).json());
        if (tab === "explorer") setObjects(await (await fetch(API + "/cache/objects")).json());
      } catch { setStats(null); }
    };
    load();
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, [tab]);

  const startSim = async () => {
    await post("/cache/config", { policy, capacity_bytes: +capacity });
    setHistory([]);
    await post("/simulate", { requests: +nReq, drift: withDrift });
  };

  return (
    <div className="app">
      <header>
        <h1>CacheMind AI</h1>
        <span className={stats ? "online" : "offline"}>{stats ? "● Online" : "● Backend offline"}</span>
      </header>

      <nav>
        {["overview", "explorer", "simulation", "monitor"].map(t =>
          <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>{t}</button>)}
      </nav>

      {stats && tab === "overview" && <>
        <div className="cards">
          <Card title="Hit ratio" value={(stats.hit_ratio * 100).toFixed(1) + "%"} />
          <Card title="Requests" value={stats.requests} />
          <Card title="Memory used" value={Math.round(stats.used_bytes / stats.capacity_bytes * 100) + "%"} />
          <Card title="Active policy" value={stats.active_policy} />
          <Card title="Evictions" value={stats.evictions} />
          <Card title="DB time spent" value={(stats.total_miss_cost_ms / 1000).toFixed(1) + " s"} />
        </div>
        <div className="panel">
          <h3>Hit ratio over time</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={history}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="t" /><YAxis domain={[0, 100]} unit="%" /><Tooltip />
              <Line type="monotone" dataKey="hit" stroke="#4f8cff" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </>}

      {tab === "explorer" && <div className="panel">
        <h3>Cached objects (oldest first)</h3>
        <table>
          <thead><tr><th>Key</th><th>Size (B)</th><th>DB cost (ms)</th><th>Reuse probability</th><th>Decision</th></tr></thead>
          <tbody>{objects.map(o =>
            <tr key={o.key}><td>{o.key}</td><td>{o.size}</td><td>{o.cost_ms}</td>
              <td>{(o.reuse_probability * 100).toFixed(0)}%</td>
              <td className={o.reuse_probability < 0.3 ? "evict" : "keep"}>{o.reuse_probability < 0.3 ? "Evict soon" : "Keep"}</td></tr>)}
          </tbody>
        </table>
      </div>}

      {tab === "simulation" && <div className="panel">
        <h3>Run a simulation</h3>
        <label>Policy <select value={policy} onChange={e => setPolicy(e.target.value)}>
          {POLICIES.map(p => <option key={p}>{p}</option>)}</select></label>
        <label>Cache size (bytes) <input type="number" value={capacity} onChange={e => setCapacity(e.target.value)} /></label>
        <label>Requests <input type="number" value={nReq} onChange={e => setNReq(e.target.value)} /></label>
        <label><input type="checkbox" checked={withDrift} onChange={e => setWithDrift(e.target.checked)} /> Flash sale halfway (drift)</label>
        <button className="primary" disabled={sim?.running} onClick={startSim}>
          {sim?.running ? `Running ${sim.done}/${sim.total}` : "Start simulation"}</button>
        <p className="hint">Switch to the Overview tab to watch the graph live.</p>
      </div>}

      {tab === "monitor" && drift && <div className="panel">
        <h3>Model monitor</h3>
        <p>Selected policy: <b>{drift.policy}</b> · Active now: <b>{drift.active_policy}</b> · Model error: <b>{drift.model_error ?? "-"}</b></p>
        <h4>Events</h4>
        {drift.events.length === 0 ? <p className="hint">No switches yet.</p> :
          <ul>{drift.events.slice().reverse().map((e, i) =>
            <li key={i}><b>{e.time}</b> (request {e.request}): {e.event}</li>)}</ul>}
      </div>}
    </div>
  );
}