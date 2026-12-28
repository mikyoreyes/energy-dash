import { useEffect, useState } from "react";
import { Snapshot } from "../lib/api";

/**
 * Power-bus diagram. Four sources around Home; each ribbon's width scales with
 * power and its dashes travel in the direction of flow.
 * Wide:   Solar ─┐                 Compact:  Solar   Grid
 *         Battery ┴─ Home ─ Grid                 \   /
 *                                                 Home
 *                                                  |
 *                                                Battery
 */
type Pt = { x: number; y: number };
type Today = { pv?: number; load?: number; imp?: number; exp?: number };

const NODE = { w: 138, h: 70 };
const MAX_W = 14; // ribbon px at >= 8 kW
const MIN_ON = 30; // W below which a flow is "idle"

const layouts = {
  wide: {
    W: 640, H: 230,
    solar: { x: 16, y: 16 }, battery: { x: 16, y: 230 - NODE.h - 16 },
    home: { x: (640 - NODE.w) / 2, y: (230 - NODE.h) / 2 }, grid: { x: 640 - NODE.w - 16, y: (230 - NODE.h) / 2 },
    anchor: "horizontal" as const,
  },
  compact: {
    W: 340, H: 330,
    solar: { x: 8, y: 8 }, grid: { x: 340 - NODE.w - 8, y: 8 },
    home: { x: (340 - NODE.w) / 2, y: (330 - NODE.h) / 2 }, battery: { x: (340 - NODE.w) / 2, y: 330 - NODE.h - 8 },
    anchor: "vertical" as const,
  },
};

const fmtKw = (w: number) => {
  const a = Math.abs(w);
  return a >= 1000 ? `${(a / 1000).toFixed(a >= 10000 ? 1 : 2)} kW` : `${Math.round(a)} W`;
};
const ribbonWidth = (w: number) => 2 + Math.min(Math.abs(w) / 8000, 1) * (MAX_W - 2);

/** Smooth path between two node edges. */
function path(a: Pt, b: Pt, vertical: boolean) {
  if (vertical) {
    const dy = (b.y - a.y) / 2;
    return `M${a.x},${a.y} C${a.x},${a.y + dy} ${b.x},${b.y - dy} ${b.x},${b.y}`;
  }
  const dx = (b.x - a.x) / 2;
  return `M${a.x},${a.y} C${a.x + dx},${a.y} ${b.x - dx},${b.y} ${b.x},${b.y}`;
}

function useCompact() {
  const [c, setC] = useState(() => window.innerWidth < 640);
  useEffect(() => {
    const on = () => setC(window.innerWidth < 640);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return c;
}

export default function EnergyFlow({ s, today }: { s: Snapshot; today?: Today }) {
  const compact = useCompact();
  const L = compact ? layouts.compact : layouts.wide;
  const V = L.anchor === "vertical";

  const pv = s.pv_power_w;
  const batt = s.battery_power_w; // + discharging, - charging
  const grid = s.grid_power_w; // + importing, - exporting
  const load = s.load_power_w;

  // Edge anchors
  const edge = {
    solarOut: V ? { x: L.solar.x + NODE.w / 2, y: L.solar.y + NODE.h } : { x: L.solar.x + NODE.w, y: L.solar.y + NODE.h / 2 },
    battOut: V ? { x: L.battery.x + NODE.w / 2, y: L.battery.y } : { x: L.battery.x + NODE.w, y: L.battery.y + NODE.h / 2 },
    gridOut: V ? { x: L.grid.x + NODE.w / 2, y: L.grid.y + NODE.h } : { x: L.grid.x, y: L.grid.y + NODE.h / 2 },
    homeTopL: { x: L.home.x + NODE.w * 0.3, y: L.home.y },
    homeTopR: { x: L.home.x + NODE.w * 0.7, y: L.home.y },
    homeBottom: { x: L.home.x + NODE.w / 2, y: L.home.y + NODE.h },
    homeLeft: { x: L.home.x, y: L.home.y + NODE.h / 2 },
    homeRight: { x: L.home.x + NODE.w, y: L.home.y + NODE.h / 2 },
  };

  const flows = [
    {
      id: "solar", color: "var(--solar)", w: pv, reverse: false,
      d: V ? path(edge.solarOut, edge.homeTopL, true) : path(edge.solarOut, edge.homeLeft, false),
      label: pv > MIN_ON ? fmtKw(pv) : "no sun",
      at: V ? { x: (edge.solarOut.x + edge.homeTopL.x) / 2 - 22, y: (edge.solarOut.y + edge.homeTopL.y) / 2 }
           : { x: (edge.solarOut.x + edge.homeLeft.x) / 2, y: (edge.solarOut.y + edge.homeLeft.y) / 2 - 12 },
    },
    {
      id: "battery", color: "var(--battery)", w: batt, reverse: batt < 0,
      d: V ? path(edge.battOut, edge.homeBottom, true) : path(edge.battOut, edge.homeLeft, false),
      label: Math.abs(batt) > MIN_ON ? `${fmtKw(batt)} ${batt > 0 ? "out" : "in"}` : "idle",
      at: V ? { x: edge.homeBottom.x + 48, y: (edge.battOut.y + edge.homeBottom.y) / 2 }
           : { x: (edge.battOut.x + edge.homeLeft.x) / 2, y: (edge.battOut.y + edge.homeLeft.y) / 2 + 16 },
    },
    {
      id: "grid", color: "var(--grid)", w: grid, reverse: grid < 0,
      d: V ? path(edge.gridOut, edge.homeTopR, true) : path(edge.gridOut, edge.homeRight, false),
      label: Math.abs(grid) > MIN_ON ? `${fmtKw(grid)} ${grid > 0 ? "import" : "export"}` : "idle",
      at: V ? { x: (edge.gridOut.x + edge.homeTopR.x) / 2 + 26, y: (edge.gridOut.y + edge.homeTopR.y) / 2 }
           : { x: (edge.gridOut.x + edge.homeRight.x) / 2, y: (edge.gridOut.y + edge.homeRight.y) / 2 - 12 },
    },
  ];

  const kwh = (v?: number, fallback = 0) => `${(v ?? fallback).toFixed(1)} kWh today`;

  return (
    <svg viewBox={`0 0 ${L.W} ${L.H}`} className="flow" role="img"
      aria-label={`Solar ${fmtKw(pv)}, home ${fmtKw(load)}, battery ${Math.round(s.battery_soc_pct)} percent, grid ${fmtKw(grid)}`}>
      {flows.map((f) => {
        const on = Math.abs(f.w) > MIN_ON;
        return (
          <g key={f.id}>
            <path d={f.d} className="lane" />
            {on && (
              <path d={f.d} className="ribbon dash" stroke={f.color} strokeWidth={ribbonWidth(f.w)}
                style={{ animationDirection: f.reverse ? "reverse" : "normal" }} />
            )}
            <text x={f.at.x} y={f.at.y} textAnchor="middle" dominantBaseline="middle" className={`flow-label ${on ? "on" : ""}`}>
              {f.label}
            </text>
          </g>
        );
      })}

      <Node p={L.solar} color="var(--solar)" k="Solar" v={fmtKw(pv)} s={kwh(today?.pv, s.energy_pv_today_kwh)} />
      <Node p={L.home} color="var(--home)" k="Home" v={fmtKw(load)} s={kwh(today?.load, s.energy_load_today_kwh)} />
      <Node p={L.battery} color="var(--battery)" k="Battery" v={`${Math.round(s.battery_soc_pct)}%`}
        s={batt > MIN_ON ? "discharging" : batt < -MIN_ON ? "charging" : "idle"} soc={s.battery_soc_pct} />
      <Node p={L.grid} color="var(--grid)" k="Grid" v={fmtKw(grid)}
        s={`${(today?.imp ?? s.energy_import_today_kwh).toFixed(1)} in · ${(today?.exp ?? s.energy_export_today_kwh).toFixed(1)} out`} />
    </svg>
  );
}

function Node({ p, color, k, v, s, soc }: { p: Pt; color: string; k: string; v: string; s: string; soc?: number }) {
  return (
    <g className="node" transform={`translate(${p.x},${p.y})`}>
      <rect width={NODE.w} height={NODE.h} />
      <rect className="bar" x={0} y={0} width={4} height={NODE.h} fill={color} rx={2} />
      <text x={14} y={19} className="k">{k}</text>
      <text x={14} y={42} className="v">{v}</text>
      <text x={14} y={59} className="s">{s}</text>
      {soc != null && (
        <g transform={`translate(${NODE.w - 42}, 11)`}>
          <rect width={28} height={10} rx={2} fill="none" stroke={color} strokeWidth={1.2} />
          <rect x={29} y={3} width={2} height={4} fill={color} />
          <rect x={1.5} y={1.5} width={25 * (soc / 100)} height={7} rx={1} fill={color} />
        </g>
      )}
    </g>
  );
}
