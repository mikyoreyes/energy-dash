import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes, Link } from "react-router-dom";
import SitesList from "./pages/SitesList";
import SetupWizard from "./pages/SetupWizard";
import SiteDashboard from "./pages/SiteDashboard";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <nav className="top">
        <Link to="/" className="brand">⚡ Energy Dash</Link>
        <Link to="/setup">Add site</Link>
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
