import { useEffect, useState } from "react";
import { apiFetch } from "../../api/exchanges";

async function read<T>(url:string):Promise<T> {
  const r=await apiFetch(url);
  if(!r.ok) throw Error("Service unavailable");
  return r.json();
}
type Peak = {feeder:string; kw?:number; time?:string; status:string};
export function Overview(){
  const [refresh,setRefresh]=useState(0);
  const [day,setDay]=useState("2024-10-01");
  const [peaks,setPeaks]=useState<Peak[]>([]);
  const [forecastStatus,setForecastStatus]=useState("Loading…");
  const [pending,setPending]=useState("Loading…");
  const [flags,setFlags]=useState("Loading…");
  const [health,setHealth]=useState<Record<string,string>>({});
  useEffect(()=>{
    let active=true;
    setHealth({}); setPending("Loading…");
    for(const service of ["forecast","anomaly","knowledge","agent"]){
      read<unknown>("/overview-health/"+service).then(()=>update("Online"),()=>update("Unavailable"));
      function update(value:string){if(active)setHealth(last=>({...last,[service]:value}));}
    }
    read<{items:unknown[]}>("/api/v1/runs?status=pending_approval").then(r=>{
      if(active)setPending(r.items.length===100 ? "100+" : String(r.items.length));
    },()=>{if(active)setPending("Unavailable");});
    return ()=>{active=false;};
  },[refresh]);
  useEffect(()=>{
    let active=true;
    setPeaks([]);setForecastStatus("Loading…");setFlags("Loading…");
    if(!day)return;
    async function forecasts(){
      const metadata=await read<{feeders:string[];dates?:Record<string,string[]>}>("/api/v1/forecast/feeders");
      if(active)setForecastStatus("");
      for(const feeder of metadata.feeders){
        if(!active)return;
        let peak:Peak={feeder,status:"Unavailable"};
        try{
          const forecast=await read<{
            peak_load_kw:number;
            peak_time:string;
            fallback_used?:boolean;
            missing_history_hours?:number;
          }>("/api/v1/forecast/"+encodeURIComponent(feeder)+"?forecast_date="+day);
          peak={
            feeder,
            kw:forecast.peak_load_kw,
            time:forecast.peak_time,
            status:forecast.fallback_used
              ? `Available — fallback (${forecast.missing_history_hours ?? 0}h forward-filled)`
              : "Available"
          };
        }catch{peak.status="Unavailable";}
        if(active)setPeaks(last=>[...last,peak]);
      }
    }
    forecasts().catch(()=>{if(active)setForecastStatus("Forecast service unavailable");});
    read<{eligible:number;items:{score:number}[]}>("/api/v1/anomalies?since="+day+"&hour=12&top_k=10000").then(r=>{
      if(active)setFlags(r.eligible ? String(r.items.filter(m=>m.score>=0.5).length)+" / "+r.eligible : "No scored meters");
    },()=>{if(active)setFlags("Unavailable");});
    return ()=>{active=false;};
  },[day,refresh]);
  return <><form onSubmit={e=>{e.preventDefault();setRefresh(n=>n+1);}}><fieldset><legend>Control room snapshot</legend>
    <label>Forecast and meter scoring date<input required type="date" value={day} onChange={e=>setDay(e.target.value)}/></label></fieldset>
    <button>Refresh overview</button></form>
    <div className="overview-cards"><section><h2>Meter alerts</h2><strong>{flags}</strong><p>Random Forest scores ≥ 0.50 at noon IST, across scored meters.</p><a href="/anomalies">Open Anomaly Inbox</a></section>
    <section><h2>Pending approvals</h2><strong>{pending}</strong><p>Current operations queue</p><a href="/operations">Review runs</a></section>
    <section><h2>Service health</h2>{["forecast","anomaly","knowledge","agent"].map(k=><p key={k}>{k} · {health[k] ?? "Checking…"}</p>)}</section></div>
    <section><h2>Forecast peaks by feeder</h2>{forecastStatus && <p role="status">{forecastStatus}</p>}
    <table><thead><tr><th>Feeder</th><th>Peak demand</th><th>Time (IST)</th></tr></thead><tbody>{peaks.map(p=>
      <tr key={p.feeder}><td>{p.feeder}</td><td>{p.kw===undefined?"—":p.kw+" kW"}</td><td>{p.time?new Date(p.time).toLocaleTimeString("en-GB",{timeZone:"Asia/Kolkata",hour:"2-digit",minute:"2-digit"}):"—"}</td></tr>)}</tbody></table>
    <p><a href="/forecast">Open Forecast Explorer</a></p></section></>;
}
