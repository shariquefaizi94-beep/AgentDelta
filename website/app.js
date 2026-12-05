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
// Published sources contain synthetic data only; private local reports never leave this tab.
const REPORTS = {
  floci: {url:"floci-report.json", label:"Published Floci CI evidence · 5 December 2026"},
  fixture: {url:"report.json", label:"Offline synthetic demonstration"}
};
let generation=0;
function select(source) {
  for (const id of ["floci","fixture"]) $(id).setAttribute("aria-pressed", String(id===source));
  $("download").hidden=!source;
  if(source) $("download").href=REPORTS[source].url;
}
async function demo(source) {
  const g=++generation, file=REPORTS[source];
  select(source);
  $("report").hidden=true;
  $("status").textContent="Loading "+file.label+"…";
  try{
    const response=await fetch("./"+file.url);
    if(!response.ok)throw Error("Could not load report");
    const report=await response.json();
    if(source==="floci" && (report.report_sha256!=="9d674fbfad26960ab4bdf7f1a14f19a8830334f956061d044e088ecd68d681e1" || report.runner!=="floci-bedrock-proxy-fixture"))throw Error("Unexpected evidence identity");
    if(g===generation)render(report,file.label);
  }catch{
    if(g===generation)$("status").textContent="Report unavailable. Try the other built-in report or load a local JSON file.";
  }
}
$("file").addEventListener("change",async(e)=>{
  const file=e.target.files[0];if(!file)return;const g=++generation;
  select(null);
  $("report").hidden=true;
  $("status").textContent="Loading local report…";
  try{
    if(file.size>32_000_000)throw Error("Report too large");
    const report=JSON.parse(await file.text());
    if(g===generation)render(report,"Local report");
  }catch{
    if(g===generation){$("report").hidden=true;$("status").textContent="Could not load a valid AgentDelta v1 report.";}
  }
  e.target.value="";
});
$("floci").addEventListener("click",()=>demo("floci"));
$("fixture").addEventListener("click",()=>demo("fixture"));

const labels={
  bedrock_proxy_interaction:"Bedrock proxy interaction isolation",
  kms_sign_verify:"KMS RSA-PSS sign and verify",
  tampered_report_rejected:"Tampered report rejected",
  s3_roundtrip:"S3 evidence roundtrip",
  agentcore_registry_and_canned_invocation:"AgentCore registry + canned response",
  agentcore_canned_trace_rejected:"AgentCore canned trace rejected"
};
async function benchmark() {
  try{
    const response=await fetch("./floci-summary.json");
    if(!response.ok)throw Error("Benchmark unavailable");
    const b=await response.json(), times=b.observed_local_trial_ms;
    const keys=Object.keys(labels);
    if(b.schema_version!==1 || b.floci_version!=="2.6.0" || !b.checks || !times ||
       !keys.every(k=>["PASS","FAIL"].includes(b.checks[k])) ||
       !["min","median","max"].every(k=>Number.isFinite(times[k])&&times[k]>=0) ||
       !(times.min<=times.median && times.median<=times.max) ||
       !Number.isInteger(b.cloud_calls)||!Number.isInteger(b.reported_model_calls))throw Error("Invalid benchmark");
    const pass=keys.filter(k=>b.checks[k]==="PASS").length;
    $("checks").textContent=pass+"/"+keys.length+" passed";
    $("checks").className=pass===keys.length?"pass":"fail";
    $("bench-calls").textContent=b.reported_model_calls;
    $("median").textContent=times.median.toFixed(2)+" ms";
    $("cloud").textContent=b.cloud_calls;
    $("cloud").className=b.cloud_calls===0?"pass":"";
    $("check-list").replaceChildren();
    for(const key of keys){
      const row=el("div",undefined,"check"), value=b.checks[key];
      row.append(el("span",labels[key]),el("strong",(value==="PASS"?"✓ ":"× ")+value,tones[value]));
      $("check-list").append(row);
    }
    $("timings").replaceChildren();
    for(const [key,label] of [["min","Minimum"],["median","Median"],["max","Maximum"]]){
      const row=el("div",undefined,"time-row"), track=el("div",undefined,"track"), fill=el("div",undefined,"fill");
      fill.style.width=(times.max?100*times[key]/times.max:0)+"%";
      track.append(fill);track.setAttribute("aria-hidden","true");
      row.append(el("span",label),track,el("strong",times[key].toFixed(2)+" ms"));
      $("timings").append(row);
    }
    $("benchmark-status").textContent="Floci "+b.floci_version+" · 12 synthetic trials · 4 configurations · published 5 December 2026. AgentCore is a stub; no real LLM ran.";
  }catch{
    $("benchmark-content").hidden=true;
    $("benchmark-status").textContent="Benchmark summary unavailable. View the linked original CI evidence.";
  }
}
benchmark();
demo("floci");
