import { useState } from "react";
import { formatted, useExchanges } from "../api/exchanges";

export function RequestInspector({port}:{port:number}) {
  const entries = useExchanges();
  const [id,setId] = useState(0);
  const [copied,setCopied] = useState("");
  const entry = entries.find(item=>item.id===id) ?? entries[0];
  const body = entry ? formatted(entry.output) : "";
  return <details className="inspector"><summary>API inspector <span>{entries.length} requests</span></summary>
    <div className="inspect-body"><a href={`http://127.0.0.1:${port}/docs`} target="_blank" rel="noreferrer">Open service Swagger ↗</a>
    {entry ? <><label>Request<select value={entry.id} onChange={e=>{setId(Number(e.target.value));setCopied("");}}>
      {entries.map(item=><option key={item.id} value={item.id}>#{item.id} · {item.method} {item.url}</option>)}</select></label>
      <div className="http-meta"><b>{entry.method}</b> <code>{entry.url}</code></div>
      {entry.input && <><h3>Request body</h3><pre>{formatted(entry.input)}</pre></>}
      <h3>Response <small>{entry.status} · {entry.elapsed} ms</small></h3>
      <pre tabIndex={0}>{body || (entry.status==="Pending" ? "Waiting for response…" : "Empty response body")}</pre>
      <button disabled={!body} onClick={async()=>{try{await navigator.clipboard.writeText(body);setCopied("Response copied");}catch{setCopied("Select the response to copy it manually.");}}}>Copy response</button> <span role="status">{copied}</span>
    </> : <p>Use a panel control to see its request and response.</p>}</div></details>;
}
