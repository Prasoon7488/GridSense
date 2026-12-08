import { usePermission } from "../../app/permissions";
import { confirmDecision, saveDecision } from "./decision";
import { apiFetch } from "../../api/exchanges";
import { useEffect, useState, type FormEvent } from "react";

type Run = { ticket?: { ticket_id:string; approved_by:string; status:string } | null; run_id: string; status: string; priority_score: number; priority_breakdown: Record<string, number | string>; plan: { summary: string; evidence_limitations?: string[] }; steps: { tool: string; result: Record<string, unknown> }[] };

type RunSummary = Pick<Run, "run_id" | "status" | "priority_score">;

export function OperationsConsole() {
  const pendingOnly = new URLSearchParams(window.location.search).get("status") === "pending_approval";
  const canTriage = usePermission("triage");
  const canApprove = usePermission("approve");
  const [text, setText] = useState("");
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [updates,setUpdates] = useState<string[]>([]);

  const [complaints, setComplaints] = useState<{complaint_id:string;text:string}[]>([]);
  const [selected, setSelected] = useState("");
  useEffect(() => { apiFetch("/api/v1/complaints").then(r => { if (!r.ok) throw Error(); return r.json(); }).then(data => setComplaints(data.items)).catch(() => setError("Complaint inbox unavailable.")); }, []);
  const [history, setHistory] = useState<RunSummary[]>([]);
  const [meter, setMeter] = useState("");
  const [historyError, setHistoryError] = useState(false);
  useEffect(() => {
    let active = true;
    apiFetch(pendingOnly ? "/api/v1/runs?status=pending_approval" : "/api/v1/runs").then(async response => {
      if (!response.ok) throw Error();
      const data = await response.json();
      if (active) { setHistory(data.items); setHistoryError(false); }
    }).catch(() => { if (active) setHistoryError(true); });
    return () => { active = false; };
  }, [run,pendingOnly]);
  async function inspect(id: string) {
    setBusy(true); setError("");
    try {
      const response = await apiFetch("/api/v1/runs/" + encodeURIComponent(id));
      if (!response.ok) throw Error();
      setRun(await response.json());
    } catch { setError("Could not open this run."); }
    finally { setBusy(false); }
  }
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("run");
    if (id) void inspect(id);
  }, []);
  async function triage(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setRun(null);
    setUpdates([]);
    try {
      const response = await apiFetch("/api/v1/triage/stream", {method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({text,consumer_ref:meter.trim(),complaint_id:selected||null,channel:"console"})});
      if (!response.ok || !response.body) throw Error("Triage service returned HTTP "+response.status+".");
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "", complete = false;
      while (true) {
        const {done,value} = await reader.read();
        if (done) break;
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.type === "error") throw Error(event.message);
          if (event.type === "progress") setUpdates(previous=>[...previous,event.message]);
          if (event.type === "tool_started") setUpdates(previous=>[...previous,"Checking "+event.tool]);
          if (event.type === "observation") setUpdates(previous=>[...previous,event.step.tool+" · "+JSON.stringify(event.step.result)]);
          if (event.type === "complete") {setRun(event.run); complete=true; setUpdates([]);}
        }
      }
      if (!complete) throw Error("Triage stream ended before completion.");
    } catch (error) {setError(error instanceof Error ? error.message : "Triage unavailable.");}
    finally {setBusy(false);}
  }
  async function decide(decision: "approve" | "reject") {
    if (!run || !confirmDecision(run.run_id, decision)) return;
    setBusy(true);
    try { setRun(await saveDecision(run.run_id, decision)); setError(""); }
    catch (error) { setError(error instanceof Error ? error.message : "Could not save the decision."); } finally { setBusy(false); }
  }
  return <div className="operations">
    <div className="ops-metrics">
      <article><span>Inbox complaints</span><strong>{complaints.length}</strong></article>
      <article><span>Awaiting review in recent runs</span><strong>{historyError ? "—" : history.filter(r => r.status === "pending_approval").length}</strong></article>
      {!pendingOnly && <article><span>Escalated in recent runs</span><strong>{historyError ? "—" : history.filter(r => r.status === "escalated").length}</strong></article>}
    </div>
    {error && <p role="alert">{error}</p>}
    <div className="ops-grid"><div>
      <form onSubmit={triage}><h2>Complaint inbox</h2>
        <label>Choose complaint<select value={selected} disabled={busy} onChange={e => {
          setSelected(e.target.value); setText(complaints.find(c => c.complaint_id === e.target.value)?.text ?? "");
        }}><option value="">Enter a new complaint</option>{complaints.map(c =>
          <option key={c.complaint_id} value={c.complaint_id}>{c.complaint_id} · {c.text.slice(0,60)}</option>)}</select></label>
        {!selected && <label>Meter ID <span>(required for feeder lookup)</span><input required value={meter} onChange={e => setMeter(e.target.value)} placeholder="M000001" /></label>}
        <label>Complaint text<textarea readOnly={Boolean(selected)} required minLength={3} rows={3} value={text} onChange={e => setText(e.target.value)} /></label>
        <button disabled={!canTriage || busy || !text.trim()}>Triage complaint</button>
      </form>
      <section><h2>{pendingOnly ? "Awaiting approval" : "Recent runs"}</h2>{pendingOnly && <a href="/operations">Show all recent runs</a>}{historyError ? <p>Run history unavailable.</p> : !history.length ? <p>{pendingOnly ? "No runs awaiting approval." : "No runs loaded."}</p> :
        <ul className="run-list">{history.map(r => <li key={r.run_id}><button disabled={busy} onClick={() => inspect(r.run_id)}>
          <code>{r.run_id.slice(0,8)}</code><span>{r.status.replaceAll("_"," ")}</span><b>{r.status==="escalated" ? "Review" : r.priority_score}</b></button></li>)}</ul>}</section>
    </div><section className="ops-detail" aria-live="polite"><h2>Run review</h2>
      {busy && <p role="status">Processing request…</p>}
      {updates.length>0 && <ul>{updates.map((line,i)=><li key={i}>{line}</li>)}</ul>}
      {!run ? <p>Select a run or triage a complaint to see the proposed response.</p> : <>
        <p className="ops-status">{run.status.replaceAll("_"," ")}</p><h3>Proposed response</h3><p>{run.plan.summary}</p>
        {run.plan.evidence_limitations?.length ? <><h3>Evidence limitations</h3><ul>{run.plan.evidence_limitations.map((item,index)=><li key={index}>{item}</li>)}</ul></> : null}
        <h3>{run.status==="escalated" ? "Partial priority evidence · manual review required" : "Priority score · "+run.priority_score}</h3><dl>{Object.entries(run.priority_breakdown).map(([name,value]) =>
          <div key={name}><dt>{name.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}</dl>
        {run.ticket && <p>Ticket <strong>{run.ticket.ticket_id}</strong> · {run.ticket.status} · approved by {run.ticket.approved_by}</p>}
        <h3>Evidence trace</h3>{!run.steps.length && <p>No tool observations recorded.</p>}{run.steps.map((step,index) =>
          <details key={index}><summary>{index+1}. {step.tool.replaceAll("_"," ")}</summary><pre>{JSON.stringify(step.result,null,2)}</pre></details>)}
        {canApprove && run.status === "pending_approval" && <div className="ops-decision">
          <button disabled={busy} onClick={() => decide("approve")}>Approve and create ticket</button>{" "}
          <button disabled={busy} onClick={() => decide("reject")}>Reject</button></div>}
      </>}
    </section></div></div>;
}



