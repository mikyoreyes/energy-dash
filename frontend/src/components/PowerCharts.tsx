import { Area, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Snapshot } from "../lib/api";

type Row = { ts: number; PV: number; Home: number; Grid: number; Battery: number; SOC: number };

const COLORS: Record<string, string> = {
  PV: "var(--solar)",
  Home: "var(--home)",
  Grid: "var(--grid)",
  Battery: "var(--battery)",
};

const fmtTime = (ms: number, long: boolean) =>
  new Date(ms).toLocaleString([], long ? { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" } : { hour: "2-digit", minute: "2-digit" });

export default function PowerCharts({ history, longRange }: { history: Snapshot[]; longRange: boolean }) {
  const rows: Row[] = history.map((h) => ({
    ts: new Date(h.ts).getTime(),
    PV: h.pv_power_w / 1000,
    Home: h.load_power_w / 1000,
    Grid: h.grid_power_w / 1000,
    Battery: h.battery_power_w / 1000,
    SOC: h.battery_soc_pct,
  }));

  if (rows.length < 2) return <p className="muted">Collecting readings — the chart fills in after a few minutes.</p>;

  const axis = { stroke: "var(--line)", tick: { fill: "var(--ink-2)", fontSize: 12 }, tickLine: false as const };
  const tickFmt = (v: number) => fmtTime(v, longRange);
  const ticks = niceTicks(rows[0].ts, rows[rows.length - 1].ts);

  return (
    <div>
      <div className="legend" aria-hidden>
        <span><i className="area" style={{ background: COLORS.PV }} /> Solar</span>
        <span><i style={{ background: COLORS.Home }} /> Home</span>
        <span><i style={{ background: COLORS.Grid }} /> Grid (+ import / − export)</span>
        <span><i style={{ background: COLORS.Battery }} /> Battery (+ discharge / − charge)</span>
      </div>

      <div className="chart-wrap">
        <ResponsiveContainer width="100%" height={240}>
          <ComposedChart data={rows} syncId="site" margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
            <XAxis dataKey="ts" type="number" domain={["dataMin", "dataMax"]} scale="time" tickFormatter={tickFmt} ticks={ticks} minTickGap={40} {...axis} />
            <YAxis unit=" kW" width={58} axisLine={false} {...axis} />
            <ReferenceLine y={0} stroke="var(--line)" />
            <Tooltip content={<Tip longRange={longRange} />} cursor={{ stroke: "var(--ink-2)", strokeDasharray: "3 3" }} isAnimationActive={false} />
            <Area type="monotone" dataKey="PV" stroke={COLORS.PV} fill={COLORS.PV} fillOpacity={0.18} strokeWidth={1.5} dot={false} isAnimationActive={false} />
            <Line type="monotone" dataKey="Home" stroke={COLORS.Home} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line type="monotone" dataKey="Grid" stroke={COLORS.Grid} strokeWidth={1.5} dot={false} isAnimationActive={false} />
            <Line type="monotone" dataKey="Battery" stroke={COLORS.Battery} strokeWidth={1.5} dot={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-wrap">
        <ResponsiveContainer width="100%" height={90}>
          <ComposedChart data={rows} syncId="site" margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
            <XAxis dataKey="ts" type="number" domain={["dataMin", "dataMax"]} scale="time" tickFormatter={tickFmt} minTickGap={48} hide />
            <YAxis domain={[0, 100]} ticks={[0, 50, 100]} unit="%" width={58} axisLine={false} {...axis} />
            <Tooltip content={() => null} cursor={{ stroke: "var(--ink-2)", strokeDasharray: "3 3" }} isAnimationActive={false} />
            <Area type="monotone" dataKey="SOC" stroke={COLORS.Battery} fill={COLORS.Battery} fillOpacity={0.15} strokeWidth={1.5} dot={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="note">Battery charge, %</p>
    </div>
  );
}

function Tip({ active, payload, label }: { active?: boolean; payload?: { dataKey: string; value: number; payload: Row }[]; label?: number; longRange: boolean }) {
  if (!active || !payload?.length || label == null) return null;
  const soc = payload[0].payload.SOC;
  return (
    <div className="tip">
      <div className="t">{fmtTime(label, true)}</div>
      {payload.map((p) => (
        <div className="r" key={p.dataKey}>
          <span><i style={{ background: COLORS[p.dataKey] }} />{p.dataKey === "PV" ? "Solar" : p.dataKey}</span>
          <b>{p.value.toFixed(2)} kW</b>
        </div>
      ))}
      <div className="r">
        <span><i style={{ background: COLORS.Battery, opacity: 0.5 }} />Charge</span>
        <b>{Math.round(soc)}%</b>
      </div>
    </div>
  );
}

/** Ticks on round hours: hourly ≤ 8 h, 3-hourly ≤ 36 h, else daily at midnight. */
function niceTicks(from: number, to: number): number[] {
  const span = (to - from) / 36e5;
  const stepH = span <= 8 ? 1 : span <= 36 ? 3 : 24;
  const d = new Date(from);
  d.setMinutes(0, 0, 0);
  if (stepH === 24) d.setHours(0);
  else d.setHours(Math.ceil(d.getHours() / stepH) * stepH);
  const out: number[] = [];
  for (let t = d.getTime(); t <= to; t += stepH * 36e5) if (t >= from) out.push(t);
  return out;
}
