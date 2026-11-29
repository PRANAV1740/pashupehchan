import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { I18nProvider } from "./i18n";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <I18nProvider>
      <App />
    </I18nProvider>
  </StrictMode>
);

/**
 * Service worker: production builds only (see sw-template.js). A new build waits
 * in the background; the app shows "update available — reload", which activates
 * it. In development any old worker is removed so the dev server is never shadowed.
 */
if ("serviceWorker" in navigator) {
  if (import.meta.env.PROD) {
    let reloading = false;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (!reloading) {
        reloading = true;
        window.location.reload();
      }
    });
    navigator.serviceWorker
      .register("/sw.js")
      .then((reg) => {
        const announce = (worker: ServiceWorker) => window.dispatchEvent(new CustomEvent("pashu-update", { detail: worker }));
        if (reg.waiting && navigator.serviceWorker.controller) announce(reg.waiting);
        reg.addEventListener("updatefound", () => {
          const w = reg.installing;
          w?.addEventListener("statechange", () => {
            if (w.state === "installed" && navigator.serviceWorker.controller) announce(w);
          });
        });
      })
      .catch(() => {
        /* offline shell unavailable; the app still works online */
      });
  } else {
    navigator.serviceWorker
      .getRegistrations()
      .then((regs) => regs.forEach((r) => r.unregister()))
      .catch(() => {});
  }
}
