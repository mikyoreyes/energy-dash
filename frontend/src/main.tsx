import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes, Link } from "react-router-dom";
import SitesList from "./pages/SitesList";
import SetupWizard from "./pages/SetupWizard";
import SiteDashboard from "./pages/SiteDashboard";
import "./styles.css";

type Theme = "dark" | "light";
function readTheme(): Theme {
  try {
    const t = localStorage.getItem("theme");
    if (t === "light" || t === "dark") return t;
  } catch {}
  return "dark";
}
function applyTheme(t: Theme) {
  if (t === "light") document.documentElement.setAttribute("data-theme", "light");
  else document.documentElement.removeAttribute("data-theme");
  try { localStorage.setItem("theme", t); } catch {}
}
function ThemeToggle() {
  const [t, setT] = React.useState<Theme>(readTheme);
  React.useEffect(() => applyTheme(t), [t]);
  return (
    <button className="theme" onClick={() => setT(t === "dark" ? "light" : "dark")} aria-label="Switch color theme">
      {t === "dark" ? "Light mode" : "Dark mode"}
    </button>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <nav className="top">
        <Link to="/" className="brand"><i /> Energy Dash</Link>
        <Link to="/setup">Add site</Link>
        <ThemeToggle />
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<SitesList />} />
          <Route path="/setup" element={<SetupWizard />} />
          <Route path="/sites/:id" element={<SiteDashboard />} />
        </Routes>
      </main>
    </BrowserRouter>
  </React.StrictMode>
);
