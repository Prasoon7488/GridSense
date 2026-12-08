import { apiFetch } from "./exchanges";
export interface Citation {
  document: string;
  version?: string | null;
  page: number;
  section: string;
  snippet: string;
}

interface Answer {
  answer: string;
  refused: boolean;
  reason: string | null;
  citations: Citation[];
}

export async function askKnowledge(question: string): Promise<Answer> {
  const response = await apiFetch("/api/v1/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, filters: {} }),
    signal: AbortSignal.timeout(120000)
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    if (error?.detail?.code === "MISSING_GROQ_KEY") {
      throw new Error("Set GROQ_API_KEY in services/knowledge/.env on your laptop, then ask again.");
    }
    throw new Error("The Knowledge service is unavailable. Please try again.");
  }
  return response.json();
}

