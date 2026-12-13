/// <reference types="vite/client" />
// Optional split hosting: when VITE_API_URL is set (e.g. https://my-api.onrender.com),
// requests to /api/* and /health go straight to that backend instead of the
// frontend's own origin. Unset (dev proxy, Vercel rewrite, single-service Docker)
// it does nothing and URLs stay relative.
const base = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, "");

if (base) {
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    if (typeof input === "string" && (input.startsWith("/api/") || input === "/health")) {
      return nativeFetch(base + input, init);
    }
    return nativeFetch(input, init);
  };
}
