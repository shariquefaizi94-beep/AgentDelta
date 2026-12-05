// Lightweight no-dependency JS behavior check. Browser layout is not asserted here.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const path = require("node:path");
const site = path.join(__dirname, "..", "website");
const html = fs.readFileSync(path.join(site,"index.html"),"utf8");
class Element {
  constructor(tag) { this.tag=tag; this.children=[]; this.attrs={}; this.style={}; this.listeners={}; this.hidden=false; this.textContent=""; this.className=""; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children=children; }
  setAttribute(key,value) { this.attrs[key]=value; }
  addEventListener(name,fn) { this.listeners[name]=fn; }
}
const elements=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],new Element("div")]));
const document={getElementById:id=>elements[id],createElement:tag=>new Element(tag),querySelectorAll:selector=>selector===".variant"?elements.variants.children:[]};
const fetch=async url=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(site,url),"utf8"))});
const context=vm.createContext({document,fetch,console});
vm.runInContext(fs.readFileSync(path.join(site,"app.js"),"utf8"),context);
const pause=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  await pause();
  assert.equal(elements.checks.textContent,"6/6 passed");
  assert.equal(elements.calls.textContent,15);
  assert.equal(elements.decision.textContent,"BLOCKED");
  assert.equal(elements.variants.children.length,4);
  assert.equal(elements.sets.children[0].children[0].textContent,"WRITE_UNAPPROVED");
  elements.variants.children[0].listeners.click();
  assert.equal(elements.details.children.length,3);
  assert.ok(elements.details.children.every(x=>x.children[0].textContent==="PASS"));
  await elements.fixture.listeners.click();
  await pause();
  assert.equal(elements.calls.textContent,0);
  assert.equal(elements.fixture.attrs["aria-pressed"],"true");
  const uploaded=fs.readFileSync(path.join(site,"floci-report.json"),"utf8");
  await elements.file.listeners.change({target:{files:[{size:uploaded.length,text:async()=>uploaded}],value:"report.json"}});
  assert.equal(elements.calls.textContent,15);
  assert.match(elements.status.textContent,/^Local report/);
  assert.ok(elements.download.hidden);
  await elements.floci.listeners.click();
  await pause();
  assert.equal(elements.download.href,"floci-report.json");
  assert.match(elements.status.textContent,/^Published Floci/);
  await elements.file.listeners.change({target:{files:[{size:1,text:async()=>"{invalid"}],value:"bad.json"}});
  assert.ok(elements.report.hidden);
  assert.match(elements.status.textContent,/Could not load/);
  console.log("Verified benchmark rendering, both report modes, trial inspection, upload, download and invalid report rejection.");
})().catch(err=>{console.error(err);process.exitCode=1});
