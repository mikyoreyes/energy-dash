import { Snapshot, kw } from "../lib/api";

/** PV / Battery / Home / Grid flow diagram. Arrows animate in the direction of power flow. */
export default function EnergyFlow({ s }: { s: Snapshot }) {
  const pv = s.pv_power_w;
  const batt = s.battery_power_w; // + discharge, - charge
  const grid = s.grid_power_w; // + import, - export
  const load = s.load_power_w;

  const flows = [
    { id: "pv-home", from: [120, 60], to: [200, 160], on: pv > 20, w: pv, label: kw(pv) },
    { id: "batt-home", from: [60, 260], to: [200, 160], on: Math.abs(batt) > 20, w: Math.abs(batt), label: kw(batt), rev: batt < 0 },
    { id: "grid-home", from: [340, 260], to: [200, 160], on: Math.abs(grid) > 20, w: Math.abs(grid), label: kw(grid), rev: grid < 0 },
  ];

  return (
    <svg viewBox="0 0 400 320" className="flow">
      <defs>
        <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="currentColor" />
        </marker>
      </defs>
      {flows.map((f) => {
        const [x1, y1] = f.rev ? f.to : f.from;
        const [x2, y2] = f.rev ? f.from : f.to;
        const width = 2 + Math.min(f.w / 1000, 6);
        return (
          <g key={f.id} className={f.on ? "flow-on" : "flow-off"}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} strokeWidth={width} markerEnd={f.on ? "url(#arr)" : undefined} />
            <text x={(x1 + x2) / 2 + (x2 > x1 ? 14 : -14)} y={(y1 + y2) / 2 + (f.id === "pv-home" ? -14 : 14)} textAnchor="middle">
              {f.on ? f.label : "—"}
            </text>
          </g>
        );
      })}
      <Node x={120} y={60} title="Solar" value={kw(pv)} sub={`${s.energy_pv_today_kwh.toFixed(1)} kWh today`} cls="pv" />
      <Node x={200} y={160} title="Home" value={kw(load)} sub={`${s.energy_load_today_kwh.toFixed(1)} kWh today`} cls="home" />
      <Node x={60} y={260} title="Battery" value={`${s.battery_soc_pct.toFixed(0)}%`} sub={batt > 20 ? "discharging" : batt < -20 ? "charging" : "idle"} cls="batt" />
      <Node x={340} y={260} title="Grid" value={kw(grid)} sub={grid > 20 ? "importing" : grid < -20 ? "exporting" : "idle"} cls="grid" />
    </svg>
  );
}

function Node({ x, y, title, value, sub, cls }: { x: number; y: number; title: string; value: string; sub: string; cls: string }) {
  return (
    <g className={`node ${cls}`} transform={`translate(${x},${y})`}>
      <circle r={38} />
      <text y={-10} textAnchor="middle" className="t">
        {title}
      </text>
      <text y={8} textAnchor="middle" className="v">
        {value}
      </text>
      <text y={24} textAnchor="middle" className="s">
        {sub}
      </text>
    </g>
  );
}
