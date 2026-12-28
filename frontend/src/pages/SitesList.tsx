import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Site, kw } from "../lib/api";

export default function SitesList() {
  const [sites, setSites] = useState<Site[] | null>(null);

  useEffect(() => {
    const load = () => api.sites().then(setSites);
    load();
    const t = setInterval(load, 15_000);
    return () => clearInterval(t);
  }, []);

  if (!sites) return <div className="muted">Loading…</div>;

  return (
    <div>
      <header className="site-head">
        <h1>Sites</h1>
        <Link to="/setup" className="btn">
          + Add site
        </Link>
      </header>
      {sites.length === 0 && (
        <div className="panel empty">
          <p>No sites yet.</p>
          <Link to="/setup" className="btn">
            Set up your first inverter
          </Link>
        </div>
      )}
      <div className="cards">
        {sites.map((s) => (
          <Link key={s.id} to={`/sites/${s.id}`} className="card">
            <strong>{s.name}</strong>
            <span className="muted">{s.driver_id}</span>
            {s.latest ? (
              <span className="live">
                <span>Solar <b>{kw(s.latest.pv_power_w)}</b></span>
                <span>Home <b>{kw(s.latest.load_power_w)}</b></span>
                <span>Battery <b>{s.latest.battery_soc_pct.toFixed(0)}%</b></span>
              </span>
            ) : (
              <span className="muted">no data yet</span>
            )}
            <span className={`tag ${s.status.ok === false ? "bad" : "ok"}`}>{s.status.ok === false ? "Unreachable" : "Online"}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}
