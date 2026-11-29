import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

/** Emit sw.js with this build's version and precache list (see sw-template.js). */
function serviceWorker(): Plugin {
  return {
    name: "pashu-service-worker",
    apply: "build",
    generateBundle(_options, bundle) {
      const assets = Object.keys(bundle)
        .filter((f) => !f.endsWith(".map") && f !== "sw.js")
        .sort();
      const precache = ["/", "/index.html", "/manifest.webmanifest", "/icon.svg", ...assets.map((a) => `/${a}`)];
      const template = readFileSync(fileURLToPath(new URL("./sw-template.js", import.meta.url)), "utf8");
      // New cache name whenever the assets OR the worker logic change.
      const version = createHash("sha256").update(assets.join("|")).update(template).digest("hex").slice(0, 12);
      const source = template.replace("__VERSION__", version).replace("__PRECACHE__", JSON.stringify([...new Set(precache)]));
      this.emitFile({ type: "asset", fileName: "sw.js", source });
    },
  };
}

// The API base is read at runtime from VITE_API_URL / VITE_API_BASE (defaults to localhost:8000).
export default defineConfig({
  plugins: [react(), serviceWorker()],
  server: {
    host: true, // expose on LAN so a phone can reach the dev server
    port: 5173,
  },
});
