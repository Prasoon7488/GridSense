import { apiFetch } from "../../api/exchanges";
import { useState, type FormEvent } from "react";

export function InspectionFeedback({ meter }: { meter: string }) {
  const [open, setOpen] = useState(false);
  const [inspector, setInspector] = useState("");
  const [outcome, setOutcome] = useState("");
  const [notes, setNotes] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !inspector.trim() || !outcome) return;
    if (!window.confirm("Save the inspection outcome " + outcome + " for " + meter + "?")) return;
    const submission = key || crypto.randomUUID();
    setKey(submission);
    setBusy(true);
    setError("");
    try {
      const response = await apiFetch("/api/v1/anomalies/" + encodeURIComponent(meter) + "/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": submission },
        body: JSON.stringify({ inspector: inspector.trim(), outcome, notes: notes.trim() })
      });
      if (!response.ok) throw new Error();
      setSaved((await response.json()).inspection_id);
    } catch {
      setError("Could not confirm the save. Retry to check the same submission.");
    } finally {
      setBusy(false);
    }
  }

  if (saved) return <p role="status">Inspection recorded: {saved}</p>;
  if (!open) return <button onClick={() => setOpen(true)}>Record inspection</button>;
  return <form onSubmit={submit}>
    <fieldset disabled={busy || Boolean(key)}><legend>Inspection for {meter}</legend>
      <label>Inspector ID<input required maxLength={120} value={inspector}
        onChange={e => setInspector(e.target.value)} /></label>
      <label>Outcome<select required value={outcome} onChange={e => setOutcome(e.target.value)}>
        <option value="">Select outcome</option>
        <option value="confirmed">Confirmed anomaly</option>
        <option value="false_positive">False positive</option>
        <option value="no_issue">No issue</option>
        <option value="access_denied">Access denied</option>
      </select></label>
      <label>Notes (optional)<textarea rows={2} maxLength={2000} value={notes}
        onChange={e => setNotes(e.target.value)} /></label>
    </fieldset>
    <button disabled={busy || !inspector.trim() || !outcome}>{busy ? "Saving…" : key ? "Retry save" : "Save inspection"}</button>
    {!key && <button type="button" onClick={() => setOpen(false)}>Cancel</button>}
    {error && <p role="alert">{error}</p>}
  </form>;
}

