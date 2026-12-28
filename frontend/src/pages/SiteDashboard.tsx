import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Area, ComposedChart, CartesianGrid, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import EnergyFlow from "../components/EnergyFlow";
import { api, Site, Snapshot, Summary } from "../lib/api";

export default function SiteDashboard() {
  const { id } = useParams();
  const siteId = Number(id);
  const nav = useNavigate();
  const [site, setSite] = useState<Site | null>(null);
  const [live, setLive] = useState<Snapshot | null>(null);
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [wsState, setWsState] = useState<"connecting" | "live" | "offline">("connecting");

  useEffect(() => {
    let alive = true;
    const load = async () => {
      const sites = await api.sites();
      const s = sites.find((x) => x.id === siteId) ?? null;
      if (!alive) return;
      setSite(s);
      if (s?.latest) setLive((l) => l ?? s.latest);
      setHistory(await api.history(siteId, 24));
      setSummary(await api.summary(siteId));
    };
    load();
    const t = setInterval(load, 60_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [siteId]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: number | undefined;
    const connect = () => {
      ws = api.liveSocket(siteId);
      ws.onopen = () => setWsState("live");
      ws.onmessage = (ev) => setLive(JSON.parse(ev.data));
      ws.onclose = () => {
        setWsState("offline");
        retry = window.setTimeout(connect, 3000);
      };
    };
    connect();
    return () => {
      window.clearTimeout(retry);
      ws?.close();
    };
  }, [siteId]);

  async function remove() {
    if (!site || !confirm(`Delete site "${site.name}" and its readings?`)) return;
    await api.deleteSite(site.id);
    nav("/");
  }

  if (!site) return <div className="muted">Loading…</div>;

  const chart = history.map((h) => ({
    t: new Date(h.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    PV: h.pv_power_w / 1000,
    Load: h.load_power_w / 1000,
    Grid: h.grid_power_w / 1000,
    Battery: h.battery_power_w / 1000,
    SOC: h.battery_soc_pct,
  }));

  return (
    <div>
      <header className="site-head">
        <div>
          <Link to="/" className="muted">
            ← All sites
          </Link>
          <h1>{site.name}</h1>
          <span className="muted">
            {site.driver_id} · every {site.poll_seconds}s ·{" "}
            <span className={`dot ${wsState === "live" && site.status.ok !== false ? "ok" : "bad"}`} />{" "}
            {site.status.ok === false ? `error: ${site.status.error}` : wsState}
          </span>
        </div>
        <button className="ghost danger" onClick={remove}>
          Delete site
        </button>
      </header>

      <div className="grid2">
        <section className="panel">
          <h2>Live</h2>
          {live ? <EnergyFlow s={live} /> : <p className="muted">Waiting for first reading…</p>}
        </section>
        <section className="panel">
          <h2>Today {summary?.date}</h2>
          {summary && summary.samples > 0 ? (
            <div className="stats">
              <Stat label="Solar produced" v={`${summary.pv_kwh} kWh`} />
              <Stat label="Home used" v={`${summary.load_kwh} kWh`} />
              <Stat label="Grid import" v={`${summary.grid_import_kwh} kWh`} />
              <Stat label="Grid export" v={`${summary.grid_export_kwh} kWh`} />
              <Stat label="Self-consumption" v={summary.self_consumption_pct != null ? `${summary.self_consumption_pct}%` : "—"} hint="share of solar used at home" />
              <Stat label="Self-sufficiency" v={summary.self_sufficiency_pct != null ? `${summary.self_sufficiency_pct}%` : "—"} hint="share of home load not from grid" />
              <Stat label="Peak solar" v={`${((summary.peak_pv_w ?? 0) / 1000).toFixed(1)} kW`} />
              <Stat label="Peak load" v={`${((summary.peak_load_w ?? 0) / 1000).toFixed(1)} kW`} />
            </div>
          ) : (
            <p className="muted">Collecting data — stats appear after a few readings.</p>
          )}
        </section>
      </div>

      <section className="panel">
        <h2>Last 24 hours</h2>
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart data={chart}>
            <CartesianGrid strokeDasharray="3 3" stroke="#2a2f3a" />
            <XAxis dataKey="t" minTickGap={40} />
            <YAxis yAxisId="kw" unit=" kW" width={60} />
            <YAxis yAxisId="pct" orientation="right" domain={[0, 100]} unit="%" width={45} />
            <Tooltip contentStyle={{ background: "#151922", border: "1px solid #2a2f3a" }} />
            <Legend />
            <Area yAxisId="kw" type="monotone" dataKey="PV" stroke="#f5b84b" fill="#f5b84b33" isAnimationActive={false} />
            <Area yAxisId="kw" type="monotone" dataKey="Load" stroke="#7aa2f7" fill="#7aa2f722" isAnimationActive={false} />
            <Line yAxisId="kw" type="monotone" dataKey="Grid" stroke="#f7768e" dot={false} isAnimationActive={false} />
            <Line yAxisId="kw" type="monotone" dataKey="Battery" stroke="#9ece6a" dot={false} isAnimationActive={false} />
            <Line yAxisId="pct" type="monotone" dataKey="SOC" stroke="#bb9af7" dot={false} strokeDasharray="4 2" isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
        <p className="muted small">Grid: positive = import, negative = export. Battery: positive = discharging, negative = charging.</p>
      </section>
    </div>
  );
}

function Stat({ label, v, hint }: { label: string; v: string; hint?: string }) {
  return (
    <div className="stat" title={hint}>
      <span className="muted">{label}</span>
      <strong>{v}</strong>
    </div>
  );
}
