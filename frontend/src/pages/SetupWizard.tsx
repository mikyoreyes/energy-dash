import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ConfigField, Discovered, Driver, Snapshot, kw } from "../lib/api";

type Step = 1 | 2 | 3;

export default function SetupWizard() {
  const nav = useNavigate();
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [step, setStep] = useState<Step>(1);
  const [driverId, setDriverId] = useState<string>("");
  const [config, setConfig] = useState<Record<string, unknown>>({});
  const [siteName, setSiteName] = useState("My home");
  const [pollSeconds, setPollSeconds] = useState(10);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; error?: string; snapshot?: Snapshot } | null>(null);
  const [saving, setSaving] = useState(false);
  const [scan, setScan] = useState<{ running: boolean; subnet?: string | null; devices?: Discovered[]; error?: string }>({ running: false });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.drivers().then(setDrivers).catch((e) => setError(String(e)));
  }, []);

  const driver = useMemo(() => drivers.find((d) => d.id === driverId), [drivers, driverId]);

  function chooseDriver(d: Driver) {
    setDriverId(d.id);
    const defaults: Record<string, unknown> = {};
    for (const f of d.config_schema) if (f.default != null) defaults[f.key] = f.default;
    setConfig(defaults);
    setTestResult(null);
    setStep(2);
  }

  async function runTest() {
    if (!driver) return;
    setTesting(true);
    setTestResult(null);
    try {
      setTestResult(await api.testDriver(driver.id, config));
    } catch (e) {
      setTestResult({ ok: false, error: String(e) });
    } finally {
      setTesting(false);
    }
  }

  async function runScan() {
    setScan({ running: true });
    try {
      const r = await api.discover();
      setScan({ running: false, ...r });
    } catch (e) {
      setScan({ running: false, error: String(e) });
    }
  }

  function useDevice(d: Discovered) {
    const next: Record<string, unknown> = { ...config, host: d.host, port: d.port };
    if (d.datalog_serial) next.datalog_serial = d.datalog_serial;
    setConfig(next);
    setTestResult(null);
  }

  async function save() {
    if (!driver) return;
    setSaving(true);
    setError(null);
    try {
      const site = await api.createSite({
        name: siteName,
        driver_id: driver.id,
        config,
        poll_seconds: pollSeconds,
        timezone: (config.timezone as string) || "Asia/Manila",
      });
      nav(`/sites/${site.id}`);
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  const vendors = useMemo(() => {
    const m = new Map<string, Driver[]>();
    for (const d of drivers) m.set(d.vendor, [...(m.get(d.vendor) ?? []), d]);
    return [...m.entries()];
  }, [drivers]);

  return (
    <div className="wizard">
      <h1>Add a site</h1>
      <ol className="steps">
        <li className={step >= 1 ? "on" : ""}>Choose inverter</li>
        <li className={step >= 2 ? "on" : ""}>Connect &amp; test</li>
        <li className={step >= 3 ? "on" : ""}>Name &amp; save</li>
      </ol>
      {error && <div className="alert err">{error}</div>}

      {step === 1 && (
        <section>
          <p className="muted">Pick the inverter installed at this site. Don't see yours? The simulator lets you explore the app meanwhile.</p>
          {vendors.map(([vendor, list]) => (
            <div key={vendor} className="vendor">
              <h3>{vendor}</h3>
              <div className="cards">
                {list.map((d) => (
                  <button key={d.id} className="card" onClick={() => chooseDriver(d)}>
                    <strong>{d.name}</strong>
                    <span className="muted">{d.models.join(" · ")}</span>
                    <span className="tag">{d.connection.replace("_", " ").replace("mock", "simulated")}</span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </section>
      )}

      {step === 2 && driver && (
        <section>
          <h2>{driver.name}</h2>
          {driver.notes && <p className="muted">{driver.notes}</p>}
          {driver.config_schema.some((f) => f.key === "host") && (
            <div className="scan">
              <div className="row" style={{ marginTop: 0 }}>
                <button type="button" className="ghost" onClick={runScan} disabled={scan.running}>
                  {scan.running ? "Scanning your network…" : "Find devices on my network"}
                </button>
                {scan.subnet && !scan.running && <span className="muted small">scanned {scan.subnet}</span>}
              </div>
              {scan.error && <div className="alert err">{scan.error}</div>}
              {scan.devices && scan.devices.length === 0 && (
                <p className="muted small">Nothing answered on the inverter ports. Make sure this computer is on the same Wi-Fi as the dongle, then enter the IP by hand.</p>
              )}
              {scan.devices && scan.devices.length > 0 && (
                <ul className="found">
                  {scan.devices.map((d) => (
                    <li key={`${d.host}:${d.port}`}>
                      <div>
                        <b>{d.host}</b> <span className="muted">:{d.port} — {d.label}</span>
                        {d.datalog_serial && <span className="muted"> · dongle {d.datalog_serial}</span>}
                        {d.note && <div className="muted small">{d.note}</div>}
                      </div>
                      <button type="button" className="ghost" onClick={() => useDevice(d)}>
                        Use
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              runTest();
            }}
          >
            {driver.config_schema.map((f) => (
              <Field key={f.key} f={f} value={config[f.key]} onChange={(v) => setConfig({ ...config, [f.key]: v })} />
            ))}
            <div className="row">
              <button type="button" className="ghost" onClick={() => setStep(1)}>
                Back
              </button>
              <button type="submit" disabled={testing}>
                {testing ? "Testing…" : "Test connection"}
              </button>
              <button type="button" disabled={!testResult?.ok} onClick={() => setStep(3)}>
                Continue
              </button>
            </div>
          </form>
          {testResult && (
            <div className={`alert ${testResult.ok ? "ok" : "err"}`}>
              {testResult.ok && testResult.snapshot ? (
                <>
                  Connected. PV {kw(testResult.snapshot.pv_power_w)} · Load {kw(testResult.snapshot.load_power_w)} · Battery{" "}
                  {testResult.snapshot.battery_soc_pct}% · Grid {kw(testResult.snapshot.grid_power_w)}
                </>
              ) : (
                <>Failed: {testResult.error}</>
              )}
            </div>
          )}
        </section>
      )}

      {step === 3 && driver && (
        <section>
          <label>
            Site name
            <input value={siteName} onChange={(e) => setSiteName(e.target.value)} />
          </label>
          <label>
            Poll every (seconds)
            <input type="number" min={2} max={600} value={pollSeconds} onChange={(e) => setPollSeconds(+e.target.value)} />
          </label>
          <div className="row">
            <button type="button" className="ghost" onClick={() => setStep(2)}>
              Back
            </button>
            <button onClick={save} disabled={saving || !siteName}>
              {saving ? "Saving…" : "Save & start monitoring"}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}

function Field({ f, value, onChange }: { f: ConfigField; value: unknown; onChange: (v: unknown) => void }) {
  const common = { id: f.key, required: f.required };
  return (
    <label>
      {f.label}
      {!f.required && <span className="muted"> (optional)</span>}
      {f.type === "select" ? (
        <select {...common} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
          <option value="">—</option>
          {f.options?.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      ) : (
        <input
          {...common}
          type={f.type === "number" ? "number" : f.type === "password" ? "password" : "text"}
          step={f.type === "number" ? "any" : undefined}
          placeholder={f.type === "ip" ? "192.168.1.50" : undefined}
          value={value == null ? "" : String(value)}
          onChange={(e) => onChange(f.type === "number" ? (e.target.value === "" ? "" : +e.target.value) : e.target.value)}
        />
      )}
      {f.help && <small className="muted">{f.help}</small>}
    </label>
  );
}
