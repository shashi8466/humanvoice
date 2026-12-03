/**
 * Where the API lives.
 *
 * Normally '/api' (the Vercel backend: sign-up, login, settings). Video and voice work needs FFmpeg and the
 * voice engine, which run on the owner's computer. That computer publishes its public tunnel address to a small
 * JSON file in Supabase Storage (backend/scripts/publish_tunnel.py); when it is online and answering, the app
 * sends all requests there, otherwise it falls back to '/api'.
 */
const CONFIG_URL: string = (import.meta as any).env?.VITE_CONFIG_URL || '';

let base = '/api';
let origin = '';   // '' = same origin; otherwise 'https://xxxx.trycloudflare.com'

export const apiBase = () => base;
export const studioOnline = () => origin !== '';

async function probe(url: string): Promise<boolean> {
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 5000);
    const r = await fetch(`${url}/api/health`, { signal: ctl.signal });
    clearTimeout(t);
    return r.ok;
  } catch {
    return false;
  }
}

export async function initApiBase(): Promise<void> {
  if (!CONFIG_URL) return;
  try {
    const r = await fetch(`${CONFIG_URL}?t=${Date.now()}`, { cache: 'no-store' });
    const cfg = r.ok ? await r.json() : null;
    const url: string | null = cfg?.url ? String(cfg.url).replace(/\/+$/, '') : null;
    if (url && (await probe(url))) {
      base = `${url}/api`;
      origin = url;
      return;
    }
  } catch {
    /* config unreachable: stay on the default backend */
  }
  base = '/api';
  origin = '';
}

/** Make '/api/media/...' links in API responses absolute when the studio runs on the owner's computer. */
export function rewriteMedia<T>(value: T): T {
  if (!origin) return value;
  const walk = (v: any): any => {
    if (typeof v === 'string') return v.startsWith('/api/media/') ? origin + v : v;
    if (Array.isArray(v)) return v.map(walk);
    if (v && typeof v === 'object') {
      const out: any = {};
      for (const k of Object.keys(v)) out[k] = walk(v[k]);
      return out;
    }
    return v;
  };
  return walk(value);
}
