import { createRoot } from "react-dom/client";
import { KnowledgeAssistant } from "../features/knowledge/KnowledgeAssistant";
import "./style.css";

createRoot(document.getElementById("root")!).render(
  <><header><strong>GridSense</strong><span>Distribution control room</span></header>
    <main><h1>Knowledge Assistant</h1><KnowledgeAssistant /></main></>
);
