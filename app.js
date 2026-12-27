"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icon = id => `<svg aria-hidden="true"><use href="#${id}"/></svg>`;
const link = url => /^https?:\/\//i.test(url) ? `href="${esc(url)}" rel="noopener noreferrer" target="_blank"` : "";
const date = (d, time=false) => new Date(d).toLocaleString("en-GB", {timeZone:"Asia/Kolkata", day:"numeric", month:"short",year:"numeric", ...(time ? {hour:"2-digit",minute:"2-digit"} : {})});
const get = key => {try{return JSON.parse(localStorage.getItem(key))}catch{return null}};
const set = (key,value) => {try{localStorage.setItem(key,JSON.stringify(value))}catch{}};
let saved = new Set(get("radar-saved") || []), view = "all", sort = "Newest first", data;
const groups = {
  Category:["layers","DRDO","PSU","MNC/Startup","IIT/NIT/NSUT"],
  Domain:["chip","VLSI/RTL","Embedded","Power/EE"],
  Location:["pin","Delhi","Noida","Gurugram","Zero-Hostel Campus"]
};
let chosen = {};
function theme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("theme").innerHTML = icon(dark ? "sun":"moon");
  $("theme").setAttribute("aria-label",dark ? "Switch to light mode":"Switch to dark mode");
  set("radar-dark",dark);
}
theme(get("radar-dark") ?? matchMedia("(prefers-color-scheme: dark)").matches);
$("theme").onclick = () => theme(document.documentElement.dataset.theme !== "dark");

function radar() {
  const repeat = (n, fn) => Array.from({length:n},(_,i)=>fn(i)).join("");
  $("map").innerHTML = `<svg viewBox="0 0 645 244" preserveAspectRatio="xMidYMid slice">
    <defs>
      <pattern id="dots" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r=".85" fill="#a0ffd4" opacity=".24"/></pattern>
      <linearGradient id="sweep" x1="0" x2="1" y1="0" y2=".66"><stop stop-color="#7bffb5" stop-opacity="0"/><stop offset=".55" stop-color="#7bffb5" stop-opacity=".08"/><stop offset="1" stop-color="#7bffb5" stop-opacity=".52"/></linearGradient>
    </defs>
    <rect width="645" height="245" fill="url(#dots)"/>
    <g transform="translate(333 128)" stroke-width="1" stroke="#9bffcd">
      <g opacity=".18">${repeat(7,i=>`<circle r="${35+i*36}"/>`)}
        <path d="M-282 0h560M0-145v290M-185-128l370 256M-185 128l370-256" stroke-dasharray="3 5"/>
      </g>
      <circle r="126" stroke-dasharray="1 7" opacity=".4"/>
      <circle r="174" stroke-dasharray="4 10" opacity=".3"/>
      ${repeat(72,i=>`<path transform="rotate(${i*5})" d="M146 0h${i%3?4:9}" opacity=".45"/>`)}
      <path d="M0 0L-32-147A150 150 0 0 1 131-73Z" fill="url(#sweep)" stroke="none"/>
      <path d="M0 0 131-73" stroke-width="1.6"/>
      ${[[0,0,"DELHI",10,-12],[83,41,"NOIDA",12,4],[-86,58,"GURUGRAM",-79,4],[82,-46,"",0,0],[-126,-72,"",0,0],[179,-10,"",0,0],[-59,-49,"",0,0]].map(([x,y,name,dx,dy])=>`
        <g transform="translate(${x} ${y})"><circle r="${name?12:8}" fill="#80ffb7" opacity=".13"/><circle r="${name?4:2.5}" fill="#adffbd"/>
        <text x="${dx}" y="${dy}" fill="#cefadd" font-family="monospace" font-size="11" letter-spacing="1" stroke="none">${name}</text></g>`).join("")}
    </g></svg>`;
}
radar();
function filters() {
  $("filters").innerHTML = Object.entries(groups).filter(([k])=>view!=="sources"||k==="Category").map(([k,[symbol,...values]])=>`
    <div class="filter"><button class="${chosen[k]?"active":""}" data-toggle="${k}" aria-expanded="false" aria-controls="${k}">
    ${icon(symbol)}${k}${icon("down")}</button><div class="menu" id="${k}" hidden>
    ${["All",...values].map(v=>`<button data-filter="${k}" data-value="${v}" aria-pressed="${(chosen[k]||"All")===v}">${v} ${(chosen[k]||"All")===v?"✓":""}</button>`).join("")}</div></div>`).join("");
  $("chips").innerHTML = Object.entries(chosen).map(([k,v])=>`<button data-filter="${k}" data-value="All">${v} ×</button>`).join("")+(Object.keys(chosen).length?'<button class="reset" data-reset>Clear all</button>':"");
}
function closeMenus(){
  document.querySelectorAll(".menu").forEach(el=>el.hidden=true);
  document.querySelectorAll("[data-toggle]").forEach(el=>el.setAttribute("aria-expanded","false"));
}
function reset(){
  chosen={}; $("query").value=""; filters(); render();
}
document.addEventListener("keydown",e=>{
  if(e.key==="Escape") {
    document.querySelector('[data-toggle][aria-expanded="true"]')?.focus();
    closeMenus();
  }
  if(e.key==="/" && e.target!==$("query") && !e.ctrlKey && !e.metaKey) {
    e.preventDefault(); $("query").focus();
  }
});
document.addEventListener("click",e=>{
  const b=e.target.closest("button");
  const wasOpen=b?.getAttribute("aria-expanded")==="true";
  closeMenus();
  if(!b)return;
  const d=b.dataset;
  if(d.toggle&&!wasOpen){$(d.toggle).hidden=false;b.setAttribute("aria-expanded","true");}
  if(d.filter){
    if(d.value==="All")delete chosen[d.filter]; else chosen[d.filter]=d.value;
    filters();render();document.querySelector(`[data-toggle="${d.filter}"]`)?.focus();
  }
  if(d.view){
    view=d.view;reset();window.scrollTo({top:0});
  }
  if("reset" in d)reset();
  if(d.save){
    if(saved.has(d.save))saved.delete(d.save);else saved.add(d.save);
    set("radar-saved",[...saved]);render();
    document.querySelector(`[data-save="${CSS.escape(d.save)}"]`)?.focus();
  }
});
$("query").oninput=()=>render();
function jobCard(j){
  const isSaved=saved.has(j.id);
  const brand=j.organization==="NXP"?'<div class="brand nxp"><span>N</span><span>X</span><span>P</span></div>':`<div class="brand">${esc(j.organization.slice(0,4).toUpperCase())}</div>`;
  return `<article class="job">
    <div class="jobhead">${brand}<div><p>${esc(j.organization)} · ${esc(j.category)}</p><h3>${esc(j.title)}</h3></div>
    <button class="save" data-save="${esc(j.id)}" aria-pressed="${isSaved}" aria-label="${isSaved?"Unsave":"Save"} ${esc(j.title)}">${icon("save")}</button></div>
    <div class="meta"><span>${icon("pin")}${esc(j.location)}</span><span>${icon("calendar")}${j.deadline?"Apply by "+date(j.deadline):"Deadline not stated"}</span>
    <span>${icon("clock")}${j.posted_on?(j.publication_source?"Posted ":"Reported ")+date(j.posted_on):"Found "+date(j.first_seen)}</span></div>
    ${j.application_note?`<p class="apply-note">${esc(j.application_note)}</p>`:""}
    <div class="jobfoot"><div class="tags">
    ${j.alert_status?`<span class="tag ${j.alert_status==="Fresh"?"green":"warm"}">${j.alert_status==="Fresh"?"Posted within 7 days":"Review only · "+esc(j.alert_status)}</span>`:""}
    ${j.stale?'<span class="tag warm">Source unavailable</span>':""}
    ${j.needs_dates?`<span class="tag warm">${icon("info")}Schedule to verify</span>`:`<span class="tag green">${j.match_score}/100 match</span>`}
    ${j.domain_tags.map(t=>`<span class="tag">${esc(t)}</span>`).join("")}
    <span class="tag green">${esc(j.cost_hostel_status)}</span></div>
    <a class="cta" ${link(j.apply_url)}>${j.linkedin?"LinkedIn post":"View posting"} ${icon("arrow")}</a></div>
    <details class="detail"><summary>Eligibility, fees &amp; accommodation</summary>
    ${j.listed_locations?`<p><strong>All listed locations</strong> · ${esc(j.listed_locations)}</p>`:""}
    ${j.duration?`<p><strong>Duration</strong> · ${esc(j.duration)}</p>`:""}
    ${j.needs_dates?"<p>Ask the employer about a May–July 2027 placement and your preferred working days.</p>":""}
    ${Object.entries({Eligibility:j.eligibility,Fees:j.terms.fees,Hostel:j.terms.hostel,Stipend:j.terms.stipend}).map(([k,v])=>`<p><strong>${k}</strong> · ${esc(v||"Not stated in the extracted text")}</p>`).join("")}
    ${j.review?`<p><strong>AI notes · verify with the source</strong> ${esc(j.review)}</p>`:""}</details></article>`;
}
function programCard(s,i){
  const top = ['M27 43V33L65 13l38 20v10M19 43h92M29 34h72M56 26h18','M28 42V25h74v17M20 42h90M35 34h60M65 25V7l15 4-15 4','M42 41V32a23 23 0 0 1 46 0v9M20 42h90M65 9V3M51 41v-9a14 19 0 0 1 28 0v9'][i%3];
  return `<a class="program" ${link(s.url)}>${icon("arrow")}<span class="tag neutral">${esc(s.city)}</span>
    <h3>${esc(s.name)}</h3><p>${esc(s.program)}</p>
    <svg class="drawing" aria-hidden="true" viewBox="0 0 130 94"><path d="${top}M22 45h86v43H22zM13 88h104M6 93h118M22 54H7v34m101-34h15v34M53 88V72a12 12 0 0 1 24 0v16M20 50h90"/>
    ${[29,42,84,97].map(x=>`<path d="M${x} 58v20h5V58z"/>`).join("")}</svg></a>`;
}
function empty(title,info,clear=false){
  return `<div class="empty">${icon("radar")}<h3>${title}</h3><p>${info}</p>${clear?'<button data-reset>Clear filters</button>':""}</div>`;
}
function sourceCard(s){
  const u=new URL(s.url);
  const label=u.searchParams.get("q")||u.hostname+((s.kind==="html"||s.kind==="aicte")?u.pathname:"");
  return `<div class="source"><div><a ${link(s.url)}>${esc(s.name)} · ${esc(s.kind.toUpperCase())} ${icon("arrow")}</a><small>${esc(label)}${s.found!=null?` · ${esc(s.found)} found · ${esc(s.matched)} matched · ${esc(s.fresh)} fresh`:""}</small></div><span class="tag ${s.status==="ok"?"green":"warm"}">${s.status==="ok"?"Checked":esc(s.status==="ValueError"?"Unreadable":s.status)}</span></div>`;
}
function render(){
  if(!data)return;
  document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  const sources=view==="sources",q=$("query").value.trim().toLowerCase();
  $("query").placeholder=sources?"Search sources…":"Search roles, companies, skills…";
  const jobs=[...data.jobs,...data.review];
  $("savedCount").textContent=jobs.filter(j=>saved.has(j.id)).length;
  const filter=j=>(!chosen.Category||j.category===chosen.Category)&&(!chosen.Domain||j.domain_tags.includes(chosen.Domain))&&
    (!chosen.Location||(chosen.Location==="Zero-Hostel Campus"?j.zero_hostel_campus:j.location.split(", ").includes(chosen.Location)))&&
    [j.organization,j.title,j.category,j.location,j.domain_tags?.join(" "),j.name,j.program,j.city,j.linkedin?"LinkedIn":"",j.application_note,sources?decodeURIComponent(j.url).replaceAll("+"," "):""].join(" ").toLowerCase().includes(q);
  let rows=(sources?data.sources:view==="review"?data.review:view==="saved"?jobs:data.jobs).filter(j=>filter(j)&&(view!=="saved"||saved.has(j.id)));
  const label=sources?"Sources":view==="review"?"Review only":view==="saved"?"Saved opportunities":"Opportunities";
  $("heading").innerHTML=`${label} <b>${rows.length}</b>`;
  $("programs").innerHTML="";
  if(sources){
    $("results").innerHTML=`<div class="toolbar">${rows.filter(s=>s.status==="ok").length} of ${rows.length} feeds and pages returned readable content. Open a source to check it directly.</div>`+ (rows.map(sourceCard).join("")||empty("No matching sources","Try a different organization.",true));
    return;
  }
  const filtered=!!q||Object.keys(chosen).length>0;
  if(!rows.length){
    $("results").innerHTML=filtered?empty("No results for these filters","Try another location, domain or search term.",true):view==="saved"?empty("No saved opportunities","Use the bookmark on a listing to save it on this device."):view==="review"?empty("No leads awaiting review","Undated or older matches appear here."):empty("No verified fresh matches","Check Review for older or undated leads. Only verified postings up to seven days old qualify for Telegram.");
  } else {
    rows.sort((a,b)=>sort==="Best match"?b.match_score-a.match_score:sort==="Deadline first"?(a.deadline||"9999").localeCompare(b.deadline||"9999"):(b.sort_date||b.first_seen).localeCompare(a.sort_date||a.first_seen));
    const active=rows.filter(j=>!j.needs_dates), leads=rows.filter(j=>j.needs_dates);
    $("results").innerHTML=`<div class="toolbar"><p>${icon("info")}${active.length?active.length+" with summer dates":"No confirmed summer schedules yet"}${leads.length?" · "+leads.length+" to verify":""}</p>
    <label class="sort">${icon("sort")}<select aria-label="Sort listings" id="order">${["Newest first","Best match","Deadline first"].map(o=>`<option ${sort===o?"selected":""}>${o}</option>`).join("")}</select></label></div>`
      + rows.map(jobCard).join("");
    $("order").onchange=e=>{sort=e.target.value;render()};
  }
  if(view==="all"&&!filtered){
    const portals=data.sources.filter(s=>s.program&&s.kind!=="web");
    if(portals.length)$("programs").innerHTML=`<div class="heading"><h2>Program watchlist</h2><span id="watchnote">Official portals · openings unconfirmed</span></div><div class="grid">${portals.map(programCard).join("")}</div>`;
  }
}
async function load(){
  try{
    // A push made with GITHUB_TOKEN may not rebuild a branch-based Pages site.
    const host=location.hostname, repo=location.pathname.split("/")[1];
    const paths=["data/jobs.json"];
    if(host.endsWith(".github.io") && /^[\w.-]+$/.test(repo))
      paths.unshift(`https://raw.githubusercontent.com/${host.split(".")[0]}/${repo}/main/data/jobs.json`);
    let snapshot;
    for(const url of paths){
      try{
        const r=await fetch(url,{cache:"no-store"});
        if(!r.ok)continue;
        const body=await r.json();
        if(Array.isArray(body.jobs)&&Array.isArray(body.sources)){snapshot=body;break}
      }catch{}
    }
    if(!snapshot)throw Error();
    data={review:[],...snapshot};
    // A cached or pre-upgrade scan may include now-expired jobs.
    const day=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Kolkata"}).format(new Date());
    data.jobs=data.jobs.filter(j=>{
      const age=(Date.parse(day)-Date.parse(j.posted_on))/86400000;
      if(j.alert_status==="Fresh"&&age>=0&&age<=7&&(!j.deadline||j.deadline>=day))return true;
      data.review.push({...j,alert_status:"Needs fresh verification"});
      return false;
    });
    $("updated").innerHTML=icon("clock")+"Last updated "+(data.updated_at?date(data.updated_at,true)+" IST":"pending");
    $("health").textContent=`${data.sources.filter(s=>s.status==="ok").length}/${data.sources.length} source checks passed ↗`;
    render();
  }catch{
    $("updated").textContent="Update unavailable";
    if(!data)$("results").innerHTML=empty("Couldn’t load listings","Check the connection or serve this directory over HTTP.")+'<button id="retry">Try again</button>';
    if($("retry"))$("retry").onclick=load;
  }
}
filters();load();setInterval(load, 15*60*1000);
