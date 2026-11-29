import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import { AuthProvider } from "./lib/auth.jsx";
import { captureUtm, loadConsentedScripts } from "./lib/consent.js";
import "./styles.css";

captureUtm();
loadConsentedScripts();
window.addEventListener("roadsight:consent", loadConsentedScripts);


createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>
);
