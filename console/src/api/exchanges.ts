import { useSyncExternalStore } from "react";

interface Exchange {
  id: number;
  method: string;
  url: string;
  input?: string;
  output: string;
  status: string;
  elapsed: number;
}

let exchanges: Exchange[] = [];
let sequence = 0;
const listeners = new Set<() => void>();
function publish(entry: Exchange) {
  exchanges = [entry, ...exchanges.filter(item => item.id !== entry.id)]
    .sort((a,b) => b.id - a.id).slice(0,20);
  listeners.forEach(notify => notify());
}
function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => { listeners.delete(notify); };
}
export function useExchanges() {
  return useSyncExternalStore(subscribe, () => exchanges);
}
export function formatted(value: string) {
  try { return JSON.stringify(JSON.parse(value), null, 2); }
  catch { return value; }
}
export async function apiFetch(url: string, init?: RequestInit): Promise<Response> {
  const start = performance.now();
  const entry: Exchange = { id: ++sequence, method: init?.method ?? "GET", url,
    input: typeof init?.body === "string" ? init.body : undefined,
    output: "", status: "Pending", elapsed: 0 };
  publish(entry);
  try {
    const headers = new Headers(init?.headers);
    headers.set("X-GridSense-Client", "console");
    const response = await fetch(url,{...init,headers});
    if (response.status === 401) window.dispatchEvent(new Event("session-expired"));
    const elapsed = Math.round(performance.now()-start);
    void response.clone().text().then(output => publish({...entry, output, elapsed, status: String(response.status)}))
      .catch(() => publish({...entry, output: "Response body unavailable", elapsed, status: String(response.status)}));
    return response;
  } catch (error) {
    publish({...entry, status: "Failed", elapsed: Math.round(performance.now()-start), output: String(error)});
    throw error;
  }
}
