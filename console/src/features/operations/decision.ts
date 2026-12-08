import { apiFetch } from "../../api/exchanges";

export type Decision = "approve" | "reject";

export function confirmDecision(id: string, decision: Decision) {
  const action = decision === "approve" ? "Approve the plan and create a ticket" : "Reject the proposed plan";
  return window.confirm(`${action} for run ${id}?`);
}

export async function saveDecision(id: string, decision: Decision) {
  const response = await apiFetch(`/api/v1/runs/${encodeURIComponent(id)}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision })
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(error.detail || "Could not save the decision.");
  }
  return response.json();
}
