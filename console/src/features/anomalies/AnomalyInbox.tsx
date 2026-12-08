import { usePermission } from "../../app/permissions";
import { apiFetch } from "../../api/exchanges";
import { InspectionFeedback } from "./InspectionFeedback";
import { useEffect, useState, type FormEvent } from "react";

interface RankedList {
  items: { meter_id: string; score: number|null; category:string; peer_score:number|null; inspection_score:number|null; features:Record<string,number|null>; reasons: string[] }[];
  model_version: string;
  skipped: number;
  scored_at: string;
}

type Detail = { category: string; model_version: string; points: {time:string;kwh:number|null;peer_band:(number|null)[]}[] };
function MeterDetail({meter,date,hour}:{meter:string;date:string;hour:string}) {
  const [info,setInfo]=useState<Detail|null>(null);
  const [message,setMessage]=useState("");
  async function load() {
    setMessage("Loading history…");
    try {
      const r=await apiFetch("/api/v1/anomalies/"+encodeURIComponent(meter)+"?"+new URLSearchParams({since:date,hour}));
      if (!r.ok) throw Error();
      setInfo(await r.json()); setMessage("");
    } catch {setMessage("Meter history unavailable.");}
  }
  return <details onToggle={e=>{if(e.currentTarget.open && !info) void load();}}>
    <summary>Meter history and peer comparison</summary>{message && <p>{message}</p>}
    {info && <><p>{info.category} · {info.model_version} · previous 24 hours</p>
      <table><thead><tr><th>Time (IST)</th><th>Meter (kWh)</th><th>Peer range (10th–90th percentile, kWh)</th></tr></thead>
      <tbody>{info.points.map(p=><tr key={p.time}><td>{new Date(p.time).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})}</td>
      <td>{p.kwh ?? "Missing"}</td><td>{p.peer_band.every(v=>v!==null) ? p.peer_band.map(v=>v?.toFixed(3)).join(" – ") : "Unavailable"}</td></tr>)}</tbody></table></>}
  </details>;
}

export function AnomalyInbox() {
  const canRecord = usePermission("feedback");
  const [feeders, setFeeders] = useState<string[]>([]);
  const [feeder, setFeeder] = useState("");
  const [date, setDate] = useState("");
  const [hour, setHour] = useState("12");
  const [limit, setLimit] = useState("5");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<RankedList | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/api/v1/anomalies/feeders", { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const metadata = await response.json();
      setFeeders(metadata.feeders);
      setFeeder(metadata.feeders[0] ?? "");
      setDate(metadata.latest_date);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Could not load feeders. Refresh to retry.");
    });
    return () => controller.abort();
  }, []);

  async function rank(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    setResult(null);
    try {
      const query = new URLSearchParams({ since: date, hour });
      const response = await apiFetch("/api/v1/anomalies/analysis/" + encodeURIComponent(feeder) + "?" + query);
      if (!response.ok) throw new Error();
      setResult(await response.json());
    } catch {
      setError("Could not load the inspection list. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return <><form onSubmit={rank} onChange={() => setResult(null)}>
    <fieldset disabled={busy}><legend>Feeder and scoring time</legend>
      <label>Feeder <select value={feeder} onChange={e => setFeeder(e.target.value)}>
        {feeders.map(id => <option key={id}>{id}</option>)}</select></label>
      <label>Scoring date <input type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
      <label>Hour (India time) <input type="number" min="0" max="23" required value={hour} onChange={e => setHour(e.target.value)} /></label>

    </fieldset><button disabled={busy || !feeder}>{busy ? "Scoring meters…" : "Analyse feeder"}</button>
  </form>
  {error && <p role="alert">{error}</p>}
  {result && <><section><h2>All meters · {feeder}</h2>
    <p>{result.items.length} meters · {result.model_version}. Scores use same-category peers and earlier inspection labels.
    The combined score averages available percentile ranks. A dash means insufficient evidence.</p>
    <div style={{overflowX:"auto"}}><table><thead><tr><th>Meter</th><th>Category</th><th>Peer deviation</th><th>Inspection model</th><th>Combined rank score</th><th>Evidence</th></tr></thead>
    <tbody>{result.items.map(item=><tr key={item.meter_id}><td>{item.meter_id}</td><td>{item.category}</td>
      {[item.peer_score,item.inspection_score,item.score].map((v,i)=><td key={i}>{v?.toFixed(3) ?? "—"}</td>)}
      <td><details><summary>Features and readings</summary><dl>{Object.entries(item.features).map(([k,v])=><div key={k}><dt>{k.replaceAll("_"," ")}</dt><dd>{v ?? "Unavailable"}</dd></div>)}</dl>
      <MeterDetail meter={item.meter_id} date={date} hour={hour}/></details></td></tr>)}</tbody></table></div>
    </section><section><h2>Inspection shortlist</h2><label>Inspection capacity (meters)
      <input type="number" min="1" step="1" value={limit} onChange={e=>setLimit(e.target.value)} /></label>
      <ol>{result.items.filter(x=>x.score!==null).slice(0,Math.max(0,Math.floor(Number(limit)))).map(item=><li key={item.meter_id}>
        <strong>{item.meter_id}</strong> · {item.score?.toFixed(3)}<p>Largest peer deviations: {item.reasons.map(r=>r.replaceAll("_"," ")).join(", ")}</p>
        {canRecord && <InspectionFeedback meter={item.meter_id}/>}</li>)}</ol>
      {!result.items.some(x=>x.score!==null) && <p>No comparable meter scores for this window.</p>}
    </section></>}</>;
}

