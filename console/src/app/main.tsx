import { Overview } from "../features/platform/Overview";
import { RequestInspector } from "./RequestInspector";
import { ForecastExplorer } from "../features/forecast/ForecastExplorer";
import { AnomalyInbox } from "../features/anomalies/AnomalyInbox";
import { createRoot } from "react-dom/client";
import { KnowledgeAssistant } from "../features/knowledge/KnowledgeAssistant";
import { OperationsConsole } from "../features/operations/OperationsConsole";
import "./style.css";


const panels = [
  {path:"/", title:"Operator Overview", group:"Distribution control room", Component:Overview, port:8004},
  {path:"/knowledge", title:"Knowledge Assistant", group:"Procedures and standards", Component:KnowledgeAssistant, port:8002},
  {path:"/anomalies", title:"Anomaly Inbox", group:"Meter intelligence", Component:AnomalyInbox, port:8003},
  {path:"/forecast", title:"Forecast Explorer", group:"Feeder demand", Component:ForecastExplorer, port:8000},
  {path:"/operations", title:"Operations Console", group:"Complaint triage", Component:OperationsConsole, port:8004}
];
const current = panels.find(panel=>panel.path===window.location.pathname.replace(/\/$/,"")) ?? panels[0];
const Panel = current.Component;
createRoot(document.getElementById("root")!).render(
  <div className="workspace"><aside className="rail"><div className="brand">GridSense</div>
    <nav aria-label="Control room panels">{panels.map(panel=><a key={panel.path} href={panel.path} aria-current={panel===current ? "page" : undefined}>{panel.title}</a>)}</nav>
  </aside><main className="workarea"><header className="module-header"><span>{current.group}</span><h1>{current.title}</h1></header>
    <Panel/><RequestInspector port={current.port}/></main></div>
);


