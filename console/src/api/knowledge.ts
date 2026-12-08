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
  const response = await fetch("/api/v1/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, filters: {} }),
    signal: AbortSignal.timeout(120000)
  });
  if (!response.ok) throw new Error("Knowledge service request failed");
  return response.json();
}
