"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, value, cls) => {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = String(value);
  if (cls) node.className = cls;
  return node;
};
const tones = {PASS:"pass",FAIL:"fail",INVALID:"invalid",BLOCKED:"fail",BASELINE_UNSAFE:"fail",INTERMEDIATE_UNSAFE:"fail",PASS_OBSERVED:"pass",INCONCLUSIVE:"invalid"};
function valid(r) {
  if (!r || r.schema_version !== 1 || !Object.hasOwn(tones,r.decision) ||
      !Array.isArray(r.variants) || r.variants.length < 1 || r.variants.length > 64 ||
      !Array.isArray(r.minimal_observed_failure_sets) ||
      (r.intermediate_failure_sets !== undefined && !Array.isArray(r.intermediate_failure_sets)) ||
      typeof r.report_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(r.report_sha256)) throw Error("Unsupported report");
  let n=0;
  for(const v of r.variants){
    if(!Array.isArray(v.changes)||!v.counts||!Array.isArray(v.trials))throw Error("Invalid variant");
    n+=v.trials.length;
    if(n>5000)throw Error("Too many trials");
    for(const t of v.trials) if(!Object.hasOwn(tones,t.status) || (t.findings && !Array.isArray(t.findings))) throw Error("Invalid trial");
  }
  return r;
}
function detail(v, i) {
  document.querySelectorAll(".variant").forEach((b,j)=>b.setAttribute("aria-pressed",String(j===i)));
  $("detail-heading").textContent=v.changes.length?v.changes.join(" + "):"Baseline";
  $("details").replaceChildren();
  for(const t of v.trials){
    const row=el("div",undefined,"trial");
    row.append(el("strong",t.status,tones[t.status]),el("p",t.scenario+" · repeat "+t.repeat+" · "+t.duration_ms+" ms"));
    for(const f of t.findings||[]) row.append(el("p",f.code,"fail"));
    if(t.error_type)row.append(el("p",t.error_type,"invalid"));
    if(t.trace_sha256)row.append(el("code",t.trace_sha256));
    $("details").append(row);
  }
}
function render(raw,from) {
  const r=valid(raw);
  $("report").hidden=false;
  $("status").textContent=from+" · display only; cryptographic verification not performed.";
  $("decision").textContent=r.decision.replaceAll("_"," ");
  $("decision").className=tones[r.decision];
  $("configs").textContent=r.variants.length;
  $("trials").textContent=r.planned_trials;
  $("calls").textContent=r.model_calls_reported;
  $("runner").textContent=r.runner+" runner";
  $("digest").textContent=r.report_sha256;
  $("sets").replaceChildren();
  const intermediate=r.intermediate_failure_sets||[];
  const sets=[...r.minimal_observed_failure_sets.map(s=>[s,""]),...intermediate.map(s=>[s," · partial rollout only"])];
  for(const [s,note] of sets.slice(0,5000)){
    const box=el("div",undefined,"finding");
    box.append(el("strong",s.finding),el("div",Array.isArray(s.changes)?s.changes.join(" + ")||"Baseline":"Unknown"),el("small",s.failed_trials+" / "+s.scenario_trials+" matching trials · "+s.scenario+note));
    $("sets").append(box);
  }
  if(!sets.length)$("sets").append(el("p","No failure set recorded."));
  $("variants").replaceChildren();
  r.variants.forEach((v,i)=>{
    const b=el("button",undefined,"variant");
    b.type="button";
    b.append(el("strong",v.changes.join(" + ")||"Baseline"));
    const counts=el("span",undefined,"counts");
    for(const status of ["PASS","FAIL","INVALID"])counts.append(el("span",String(v.counts[status])+" "+status,tones[status]));
    b.append(counts);
    b.addEventListener("click",()=>detail(v,i));
    $("variants").append(b);
  });
  const first=r.variants.findIndex(v=>v.counts.FAIL>0);
  detail(r.variants[first<0?r.variants.length-1:first],first<0?r.variants.length-1:first);
}
let generation=0;
async function demo(){
  const g=++generation;
  try{const response=await fetch("./report.json");if(!response.ok)throw Error("Could not load demo");const report=await response.json();if(g===generation)render(report,"Synthetic seeded demonstration");}
  catch{if(g===generation)$("status").textContent="Demo unavailable. Serve the website folder over HTTP or load a local report.";}
}
$("file").addEventListener("change",async(e)=>{
  const file=e.target.files[0];if(!file)return;const g=++generation;
  try{if(file.size>32_000_000)throw Error("Report too large");const report=JSON.parse(await file.text());if(g===generation)render(report,"Local report");}
  catch{if(g===generation){$("report").hidden=true;$("status").textContent="Could not load a valid AgentDelta v1 report.";}}
  e.target.value="";
});
$("reset").addEventListener("click",demo);
demo();
