import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import EnergyFlow from "../components/EnergyFlow";
import PowerCharts from "../components/PowerCharts";
import { api, Site, Snapshot, Summary } from "../lib/api";

const RANGES = [
  { id: "6h", label: "6 h", hours: 6, bucket: 2 },
  { id: "24h", label: "24 h", hours: 24, bucket: 5 },
  { id: "7d", label: "7 days", hours: 168, bucket: 30 },
] as const;

export default function SiteDashboard() {
  const { id } = useParams();
  const siteId = Number(id);
  const nav = useNavigate();
  const [site, setSite] = useState<Site | null>(null);
  const [live, setLive] = useState<Snapshot | null>(null);
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [range, setRange] = useState<(typeof RANGES)[number]["id"]>("24h");
  const [wsState, setWsState] = useState<"connecting" | "live" | "offline">("connecting");
  const r = RANGES.find((x) => x.id === range)!;

  useEffect(() => {
    let alive = true;
    const load = async () => {
      const sites = await api.sites();
      const s = sites.find((x) => x.id === siteId) ?? null;
      if (!alive) return;
      setSite(s);
      if (s?.latest) setLive((l) => l ?? s.latest);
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
    let alive = true;
    const load = () => api.history(siteId, r.hours, r.bucket).then((h) => alive && setHistory(h));
    load();
    const t = setInterval(load, 60_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [siteId, r]);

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
    if (!site || !confirm(`Delete "${site.name}" and all its readings? This can't be undone.`)) return;
    await api.deleteSite(site.id);
    nav("/");
  }

  if (!site) return <p className="muted">Loading…</p>;

  const online = wsState === "live" && site.status.ok !== false;
  const status = site.status.ok === false ? `Inverter unreachable: ${site.status.error}` : wsState === "live" ? "Live" : "Reconnecting…";

  return (
    <div>
      <header className="site-head">
        <div>
          <Link to="/" className="crumb">
            ← All sites
          </Link>
          <h1>{site.name}</h1>
          <div className="meta">
            <span>
              <span className={`dot ${online ? "ok" : ""}`} /> {status}
            </span>
            <span>·</span>
            <span>{site.driver_id}, every {site.poll_seconds}s</span>
          </div>
        </div>
        <button className="ghost danger" onClick={remove}>
          Delete site
        </button>
      </header>

      <div className="grid2">
        <section className="panel">
          <div className="panel-head">
            <h2>Right now</h2>
            {live && <span className="muted small">{new Date(live.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span>}
          </div>
          {live ? <EnergyFlow s={live} today={summary && summary.samples > 0 ? { pv: summary.pv_kwh, load: summary.load_kwh, imp: summary.grid_import_kwh, exp: summary.grid_export_kwh } : undefined} /> : <p className="muted">Waiting for the first reading…</p>}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>Today</h2>
            <span className="muted small">{summary?.date}</span>
          </div>
          {summary && summary.samples > 0 ? (
            <>
              <div className="stats">
                <Stat color="var(--solar)" k="Solar" v={summary.pv_kwh!} />
                <Stat color="var(--home)" k="Home" v={summary.load_kwh!} />
                <Stat color="var(--grid)" k="Imported" v={summary.grid_import_kwh!} />
                <Stat color="var(--grid)" k="Exported" v={summary.grid_export_kwh!} />
              </div>
              <div className="meters">
                <Meter k="Solar used at home" v={summary.self_consumption_pct} hint="share of today's solar consumed on site instead of exported" />
                <Meter k="Home powered without grid" v={summary.self_sufficiency_pct} hint="share of today's consumption covered by solar and battery" />
              </div>
              <p className="note">
                Peak solar {((summary.peak_pv_w ?? 0) / 1000).toFixed(1)} kW · peak load {((summary.peak_load_w ?? 0) / 1000).toFixed(1)} kW
              </p>
            </>
          ) : (
            <p className="muted">Today's totals appear after the first few readings.</p>
          )}
        </section>
      </div>

      <section className="panel">
        <div className="panel-head">
          <h2>Power</h2>
          <div className="seg" role="tablist" aria-label="Time range">
            {RANGES.map((x) => (
              <button key={x.id} role="tab" aria-selected={range === x.id} className={range === x.id ? "on" : ""} onClick={() => setRange(x.id)}>
                {x.label}
              </button>
            ))}
          </div>
        </div>
        <PowerCharts history={history} longRange={r.hours > 24} />
      </section>
    </div>
  );
}

function Stat({ color, k, v }: { color: string; k: string; v: number }) {
  return (
    <div className="stat">
      <span className="k">
        <i style={{ background: color }} />
        {k}
      </span>
      <span className="v">
        {v.toFixed(1)}
        <small>kWh</small>
      </span>
    </div>
  );
}

function Meter({ k, v, hint }: { k: string; v?: number | null; hint: string }) {
  return (
    <div className="meter" title={hint}>
      <span>{k}</span>
      <span className="v">{v != null ? `${Math.round(v)}%` : "—"}</span>
      <span className="bar">
        <i style={{ width: `${v ?? 0}%` }} />
      </span>
    </div>
  );
}
