export type ConfigField = {
  key: string;
  label: string;
  type: "text" | "password" | "number" | "select" | "ip";
  required: boolean;
  default: unknown;
  help?: string | null;
  options?: { value: string; label: string }[] | null;
};

export type Driver = {
  id: string;
  name: string;
  vendor: string;
  connection: string;
  models: string[];
  has_battery: boolean;
  has_grid_meter: boolean;
  notes?: string | null;
  config_schema: ConfigField[];
};

export type Snapshot = {
  ts: string;
  pv_power_w: number;
  load_power_w: number;
  battery_power_w: number;
  battery_soc_pct: number;
  grid_power_w: number;
  energy_pv_today_kwh: number;
  energy_load_today_kwh: number;
  energy_import_today_kwh: number;
  energy_export_today_kwh: number;
  extra: Record<string, unknown>;
};

export type Site = {
  id: number;
  name: string;
  driver_id: string;
  config: Record<string, unknown>;
  poll_seconds: number;
  timezone: string;
  status: { ok: boolean | null; error?: string | null; last_ts?: string | null };
  latest: Snapshot | null;
};

export type Summary = {
  date: string;
  samples: number;
  pv_kwh?: number;
  load_kwh?: number;
  grid_import_kwh?: number;
  grid_export_kwh?: number;
  battery_charge_kwh?: number;
  battery_discharge_kwh?: number;
  self_consumption_pct?: number | null;
  self_sufficiency_pct?: number | null;
  peak_pv_w?: number;
  peak_load_w?: number;
};

async function j<T>(r: Promise<Response>): Promise<T> {
  const res = await r;
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || body.error || `${res.status} ${res.statusText}`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export type Discovered = { host: string; port: number; driver_id: string | null; label: string; datalog_serial?: string; note?: string };

export const api = {
  subnet: () => j<{ subnet: string | null }>(fetch("/api/discover/subnet")),
  discover: (subnet?: string) =>
    j<{ subnet: string | null; devices: Discovered[]; error?: string }>(fetch(`/api/discover${subnet ? `?subnet=${encodeURIComponent(subnet)}` : ""}`)),
  drivers: () => j<Driver[]>(fetch("/api/drivers")),
  testDriver: (driver_id: string, config: Record<string, unknown>) =>
    j<{ ok: boolean; error?: string; snapshot?: Snapshot }>(
      fetch("/api/drivers/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ driver_id, config }),
      })
    ),
  sites: () => j<Site[]>(fetch("/api/sites")),
  createSite: (body: {
    name: string;
    driver_id: string;
    config: Record<string, unknown>;
    poll_seconds: number;
    timezone: string;
  }) =>
    j<Site>(
      fetch("/api/sites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      })
    ),
  deleteSite: (id: number) => j<void>(fetch(`/api/sites/${id}`, { method: "DELETE" })),
  history: (id: number, hours = 24, bucket = 5) =>
    j<Snapshot[]>(fetch(`/api/sites/${id}/history?hours=${hours}&bucket=${bucket}`)),
  summary: (id: number) => j<Summary>(fetch(`/api/sites/${id}/summary`)),
  liveSocket: (id: number) => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    return new WebSocket(`${proto}://${location.host}/ws/sites/${id}`);
  },
};

export const kw = (w: number) => `${(Math.abs(w) / 1000).toFixed(2)} kW`;
