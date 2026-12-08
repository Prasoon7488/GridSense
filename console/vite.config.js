import { defineConfig } from "vite";

export default defineConfig({
  server: {
    proxy: {
      "/overview-health/forecast": {target:process.env.FORECAST_API_URL || "http://127.0.0.1:8000",rewrite:()=>"/health"},
      "/overview-health/anomaly": {target:process.env.ANOMALY_API_URL || "http://127.0.0.1:8003",rewrite:()=>"/"},
      "/overview-health/knowledge": {target:process.env.KNOWLEDGE_API_URL || "http://127.0.0.1:8002",rewrite:()=>"/health"},
      "/overview-health/agent": {target:process.env.AGENT_API_URL || "http://127.0.0.1:8004",rewrite:()=>"/ready"},
      "/api/v1/forecast": process.env.FORECAST_API_URL || "http://127.0.0.1:8000",
      "/api/v1/anomalies": process.env.ANOMALY_API_URL || "http://127.0.0.1:8003",
      "/api/v1/complaints": process.env.AGENT_API_URL || "http://127.0.0.1:8004",
      "/api/v1/auth": process.env.AGENT_API_URL || "http://127.0.0.1:8004",
      "/api/v1/triage": process.env.AGENT_API_URL || "http://127.0.0.1:8004",
      "/api/v1/runs": process.env.AGENT_API_URL || "http://127.0.0.1:8004",
      "/api/v1/ask": process.env.KNOWLEDGE_API_URL || "http://127.0.0.1:8002"
    }
  }
});




