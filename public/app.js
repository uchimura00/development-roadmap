"use strict";
const $ = id => document.getElementById(id);
const svg = $("links");
let projects=[], profile, tracked=false, requestId=0;
function configureView(){
  document.title=profile?"開発ロードマップ | "+profile.name:"開発ロードマップ";
  $("board").hidden=!profile?.board;
  if(profile?.board)$("board").href=profile.board;
  else $("board").removeAttribute("href");
  for(const id of ["now","legend","syncInfo"])$(id).hidden=!tracked;
}
const palette = {
  Done:["done","✓","完了"],"In progress":["doing","●","進行中"],
  "In review":["review","◈","レビュー中"],Ready:["ready","◇","着手予定"],
  Backlog:["backlog","○","未着手"],Unknown:["unknown","?","状態未設定"],empty:["empty","–","Issueなし"]
};
let nodes, phases, selected=null, rows, groups, byTask, arrows, mode = "graph";
const labels = {graph:"visual", list:"table"};
const step = i => i===phases.length-1?"横断":String(i+1).padStart(2,"0");
function add(parent,tag,cls,txt){
  const e=document.createElement(tag);
  e.className=cls; e.textContent=txt;
  parent.append(e);
  return e;
}
function badge(parent,status,suffix=""){
  if(!tracked)return;
  const [cls,icon,label]=palette[status];
  return add(parent,"span","badge "+cls,icon+" "+label+suffix);
}
function sum(items){return items.reduce((total,n)=>total+n,0)}
function aggregate(group){
 const totals={};
 for(const n of group)for(const [status,count] of Object.entries(n.counts))totals[status]=(totals[status]||0)+count;
 return totals;
}
function warning(parent,n) {
  if (!n.checks.length) return;
  const changed = n.checks[0].newer;
  add(parent,"span","flag"+(changed?" changed":""),changed?"! 要再確認":"前提未完了");
}
function statusLine(parent,n,compact=false){
  const b=add(parent,"button","line "+palette[n.status][0],n.id+"　"+n.name);
  b.dataset.key=n.id;

  if(!compact)badge(b,n.status,n.total>1?" · "+(n.counts.Done||0)+"/"+n.total:"");
  if(!compact)judgmentLabel(b,n);
  warning(b,n);
  b.onclick=()=>inspect(n.id);
}
function counters(){
  const all=aggregate(nodes.values()),count=sum(Object.values(all));
  if(tracked&&count){
    $("ratio").textContent="Issue完了 "+(all.Done||0)+" / "+count+" 件";
    add($("ratio"),"strong","",Math.round(100*(all.Done||0)/Math.max(1,count))+"%");
  }
  else {
    const gates=[...nodes.values()].filter(n=>n.gate).length;
    $("ratio").textContent=groups.length+" 成果物　"+(nodes.size-gates)+" タスク　"+gates+" 工程判定";
  }
  $("legend").replaceChildren();
  for(const s of Object.keys(palette))if(all[s])badge($("legend"),s," "+all[s]);
  const empty=[...nodes.values()].filter(n=>!n.total).length;
  if(empty)badge($("legend"),"empty"," "+empty);
  if([...nodes.values()].some(n=>n.assessment))
    add($("legend"),"span","legendHelp","色付きの枠はカンバンの進捗、判定は共通定義による全要求の結果です。");
  $("phases").replaceChildren(); $("table").replaceChildren();
  phases.forEach((p,i)=>{
    const group=[...nodes.values()].filter(n=>n.p===i);
    const totals=aggregate(group),total=sum(Object.values(totals));
    const block=add($("phases"),"button","phase p"+i,""),line=add(block,"span","info",p);
    block.onclick=()=>{
      $(mode+"-"+i).scrollIntoView({block:"start"});
    };
    add(line,"span","minor",tracked?(total?(totals.Done||0)+"/"+total:"—"):group.length+"件");
    const track=add(block,"span","track","");
    track.hidden=!tracked;
    if(totals.Done){
      const seg=add(track,"span","done","");
      seg.style.width=100*totals.Done/total+"%";
    }
    const head=add($("table"),"h3","p"+i,step(i)+"　"+p);
    head.id="list-"+i;
    group.forEach(n=>statusLine($("table"),n));
  });
}
function workList(){
  const work=$("work"), alerts=$("alerts");
  work.replaceChildren(); alerts.replaceChildren();
  const active=[...nodes.values()].filter(t=>t.counts["In progress"]);
  $("now").querySelector("h2").textContent="進行中　"+active.length+" 件";
  for(const t of active.slice(0,3))statusLine(work,t,true);
  if(active.length>3){
    const extra=add(work,"details","","");
    add(extra,"summary","","ほか "+(active.length-3)+" 件を表示");
    for(const t of active.slice(3))statusLine(extra,t,true);
  }
  if(!active.length)add(work,"p","minor","進行中のカードはありません");
  const check=[...nodes.values()].filter(t=>t.checks.length);
  if(check.length){
    const panel=add(alerts,"details","","");
    const newer=check.filter(t=>t.checks[0].newer);
    add(panel,"summary","", [newer.length&&"要再確認 "+newer.length+" 件",check.length>newer.length&&"前提未完了 "+(check.length-newer.length)+" 件"].filter(Boolean).join("　"));
    panel.dataset.section="alerts";
    for(const n of check)statusLine(panel,n,true);
  }
}
function relationLabel(parent,kind){
  const tag=add(parent,"span",(parent.classList.contains("guide")?"":"tag ")+kind,"");
  const icon=element("svg",{class:"relation-icon",viewBox:"0 0 32 12","aria-hidden":"true"},tag);
  element("path",{class:"stem",d:"M2,6 H28"},icon);
  element("path",{d:"M25,2 L32,6 L25,10 Z"},icon);
  if(kind==="mutual")element("path",{d:"M7,2 L0,6 L7,10 Z"},icon);
  if(kind==="decision")element("path",{d:"M0,6 L5,1 L10,6 L5,11 Z"},icon);
  tag.append(kinds[kind]);
}
function checks(area,n){
  if(!n.checks.length)return;
  const box=add(area,"div","notice","");
  const newer=n.checks.filter(c=>c.newer),pending=n.checks.filter(c=>!c.newer);
  for(const [items,label] of [[newer,"完了後に更新"],[pending,"未完了の参照元"]]){
    if(!items.length)continue;
    add(box,"strong","",label);
    for(const item of items){
      const b=add(box,"button","jump",nodes.get(item.id).name+(item.conditional?"（適用条件を確認）":""));
      b.onclick=()=>inspect(item.id);
    }
  }
  add(box,"small","",newer.length?(n.version?"下の「変更の影響を確認」で、参照元ごとに判定を記録できます。":"参照元の変更内容を照合し、対象Issueで確認結果を共有してください。"):"参照元が確定したら、内容を照合してください。");
}
let originKey=null, overviewTop=0;
history.scrollRestoration="manual";

function showView(){
  const detail=nodes.get(selected);
  $("overview").hidden=Boolean(detail);
  $("taskView").hidden=!detail;
  if(detail){
    document.title=detail.id+" "+detail.name+" | 開発ロードマップ";
    $("back").textContent=mode==="graph"?"← 全体図に戻る":"← 一覧に戻る";
    $("detailTime").textContent=$("updated").textContent;
    renderDetail(detail);
  }else{
    for(const id of ["selection","sources","subject","targets","directLinks","flowBands","flowLinks"])$(id).replaceChildren();
    configureView();
    draw();
  }
}

function rememberPosition(){
  history.replaceState({...history.state,top:window.scrollY,key:document.activeElement?.dataset.key}, "", location.href);
}

function inspect(id){
  if(!nodes.has(id))return;
  if(!selected){
    overviewTop=window.scrollY;
    originKey=id;
  }
  rememberPosition();
  const url=new URL(location.href);
  url.searchParams.set("node",id);
  setDiagramParam(url);
  // A direct task URL may have no overview entry in this tab's history.
  const depth=selected?(history.state?.depth?history.state.depth+1:0):1;
  history.pushState({depth},"",url);
  selected=id;
  showView();
  window.scrollTo(0,0);
  $("taskTitle").focus({preventScroll:true});
}

function clearSelection(){
  if(!selected)return;
  if(history.state?.depth){
    history.go(-history.state.depth);
    return;
  }
  const previous=selected;
  const url=new URL(location.href);
  url.searchParams.delete("node");
  history.replaceState(null,"",url);
  selected=null;
  showView();
  const task=$(labels[mode]).querySelector('[data-key="'+(originKey||previous)+'"]');
  if(originKey)window.scrollTo(0,overviewTop);
  else task?.scrollIntoView({block:"center"});
  task?.focus({preventScroll:true});
}

async function restoreView(){
  if(!nodes)return;
  const params=new URLSearchParams(location.search);
  const next=projectFor(projects,params.get("project"));
  if(params.has("node"))readDiagramParam();
  selected=nodes.has(params.get("node"))?params.get("node"):null;
  if(profile!==next){
    profile=next;
    $("project").value=profile?.id||"general";
    renderProgress(null,"進捗を読み込んでいます…");
    await refresh();
  }else showView();
  const key=history.state?.key;
  if(selected)$("taskTitle").focus({preventScroll:true});
  else if(nodes.has(key))$(labels[mode]).querySelector('[data-key="'+key+'"]')?.focus({preventScroll:true});
  window.scrollTo(0,history.state?.top||0);
}

function switchMode(next){
  mode=next;
  for(const [button,area] of Object.entries(labels)){
    $(button).setAttribute("aria-pressed",String(next===button));
    $(area).hidden=next!==button;
  }
  document.querySelector(".reading").hidden=mode!=="graph";
  draw();
}
function renderTask(row,n,detail=false){
  const b=add(row,detail?"div":"button","node "+(tracked?palette[n.status][0]:"general"),"");
  b.dataset.key=n.id;
  b.id=(detail?"related-":"node-")+n.id;
  if(n.gate)b.classList.add("gate");
  add(b,"span","deliverable",n.id+"　"+byTask.get(n.id).name+(n.when?"　条件付き":""));
  const name=add(b,detail&&n.id!==selected?"button":"span","name",n.name);
  if(detail&&n.id!==selected)name.onclick=()=>inspect(n.id);
  if(tracked){
    const status=add(b,"span","status","");
    badge(status,n.status,n.total>1?" "+(n.counts.Done||0)+"/"+n.total:"");
    judgmentLabel(status,n);
    warning(status,n);
  }
  if(n.checks.some(c=>c.newer))b.classList.add("recheck");
  if(detail)decorateFlowCard(b,n);
  else b.onclick=()=>inspect(n.id);
}
function renderBands(area=$("bands"),layout=rows){
  const detail=area.id==="flowBands";
  area.replaceChildren();
  layout.forEach((phaseRows,i)=>{
    if(!phaseRows.length)return;
    const band=add(area,"section","band","");
    band.id=(detail?"flow-":"graph-")+i;
    const title=add(band,"h3","","");
    add(title,"span","number",step(i));
    add(title,"span","",phases[i]);
    const keys=phaseRows.flat().filter(Boolean),gates=keys.filter(id=>nodes.get(id).gate).length;
    add(title,"span","minor",detail?keys.length+" 件":(keys.length-gates)+" タスク"+(gates?" ＋ 工程判定":""));
    const grid=add(band,"div","grid","");
    for(const ids of phaseRows){
      const row=add(grid,"div","row","");
      for(const id of ids){
        if(id)renderTask(row,nodes.get(id),detail);
        else add(row,"div","unused","").setAttribute("aria-hidden","true");
      }
    }
  });
}
function element(tag,props,parent){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [key,v] of Object.entries(props))el.setAttribute(key,v);
  parent.append(el);
  return el;
}
function draw(){
  if(!nodes||selected||mode!=="graph")return;
  drawBands(svg,$("bands"),nodes,visibleEdges(nodes,arrows),"node-");
}
function drawBands(svg,area,items,edges,prefix){
  const bounds=svg.getBoundingClientRect();
  if(!bounds.width)return;
  const boxes=measureGraph(items,bounds,prefix);
  const gutter=area.getBoundingClientRect().left-bounds.left;
  svg.replaceChildren();
  const defs=element("defs",{},svg);
  for(const kind of Object.keys(kinds)){
    const marker=element("marker",{id:prefix+"arrow-"+kind,class:kind,markerWidth:9,markerHeight:9,
      refX:7,refY:4,orient:"auto-start-reverse",markerUnits:"userSpaceOnUse"},defs);
    element("path",{d:"M0,0 L7,4 L0,8 Z"},marker);
  }
  const diamond=element("marker",{id:prefix+"diamond",class:"decision",markerWidth:9,markerHeight:9,
    refX:8,refY:4,orient:"auto-start-reverse",markerUnits:"userSpaceOnUse"},defs);
  element("path",{d:"M0,4 L4,0 L8,4 L4,8 Z"},diamond);
  for(const edge of routeEdges(edges,boxes,bounds.width,gutter)){
    const {d,kind,source,target}=edge;
    const attrs={d,class:"connector "+kind,"data-source":source,"data-target":target,
      "marker-end":"url(#"+prefix+"arrow-"+kind+")"};
    if(kind==="mutual")attrs["marker-start"]="url(#"+prefix+"arrow-mutual)";
    if(kind==="decision")attrs["marker-start"]="url(#"+prefix+"diamond)";
    const path=element("path",attrs,svg);
    element("title",{},path).textContent=nodes.get(source).name+" → "+nodes.get(target).name;
  }
}
async function getJSON(url){
  const response=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(12000)});
  if(!response.ok)throw Error("Load error");
  return response.json();
}

function renderProgress(progress,message,error=false){
  const x=window.scrollX,y=window.scrollY;
  const open=[...document.querySelectorAll("details[open][data-section]")].map(e=>e.dataset.section);
  const key=document.activeElement?.dataset.key;
  tracked=Boolean(progress);
  applyProgress(nodes,progress);
  configureView();
  $("updated").classList.toggle("error",error);
  $("updated").textContent=message;
  counters();workList();renderBands();showView();
  for(const section of document.querySelectorAll("details[data-section]")){
    if(open.includes(section.dataset.section))section.open=true;
  }
  if(!selected&&nodes.has(key))$(labels[mode]).querySelector('[data-key="'+key+'"]')?.focus({preventScroll:true});
  window.scrollTo(x,y);
}

async function refresh(){
  const request=++requestId;
  if(!profile){
    renderProgress(null,"進捗を非表示にしています。");
    return;
  }
  let progress;
  try{
    progress=await getJSON(profile.progress);
    if(!progress?.counts||!Number.isFinite(Date.parse(progress.updated)))throw Error("Invalid snapshot");
  }catch{
    if(request===requestId)renderProgress(null,"進捗を取得できないため、依存関係のみ表示しています。",true);
    return;
  }
  if(request!==requestId)return;
  const time=new Date(progress.updated);
  renderProgress(progress,"進捗の取得日時 "+time.toLocaleString("ja-JP",{timeZone:"Asia/Tokyo",dateStyle:"medium",timeStyle:"short"})+" JST");
}

function changeProject(){
  const id=$("project").value;
  const url=new URL(location.href);
  url.searchParams.set("project",id);
  history.replaceState(null,"",url);
  profile=projectFor(projects,id);
  if(profile)renderProgress(null,"進捗を読み込んでいます…");
  refresh();
}

async function loadData(){
  const [model,config]=await Promise.all([getJSON("generic.json"),getJSON("projects.json").catch(()=>null)]);
  $("version").textContent="共通定義 "+model.version;
  phases=model.phases;rows=model.rows;groups=model.groups;
  nodes=new Map(model.nodes.map(n=>[n.id,n]));
  byTask=indexGroups(groups,nodes);
  arrows=model.arrows;
  for(const n of nodes.values())n.uses=model.nodes.filter(t=>Object.hasOwn(t.refs,n.id)).map(t=>t.id);
  const initial=new URLSearchParams(location.search).get("node");
  if(nodes.has(initial))selected=initial;
  if(!Array.isArray(config)||!config.length){
    renderProgress(null,"プロジェクト一覧を取得できないため、依存関係のみ表示しています。",true);
    return;
  }
  projects=config;
  const picker=$("project");
  for(const entry of projects)add(picker,"option","",entry.name).value=entry.id;
  profile=projectFor(projects,new URLSearchParams(location.search).get("project"));
  picker.value=profile?.id||"general";
  picker.disabled=false;
  picker.onchange=changeProject;
  await refresh();
  setInterval(()=>{if(profile)refresh()},5*60*1000);
}
for(const button of Object.keys(labels))$(button).onclick=()=>{if(nodes)switchMode(button)};
$("back").onclick=clearSelection;
window.addEventListener("popstate",restoreView);
// Only blank space is a return target. Card actions and text selection stay in detail.
document.addEventListener("click",event=>{
  if(!selected||event.defaultPrevented||event.button!==0||!window.getSelection()?.isCollapsed)return;
  if(event.target.matches("html,body,main,#taskView,.taskNav,#selection,#neighborhood,.diagramHeading,"+
      "#phaseFlow,.flowSummary,#flowGuide,#flowMap,#flowBands,.band,.grid,.row,.unused,#network,#sources,#targets,#subject")){
    clearSelection();
  }
});
document.addEventListener("keydown",event=>{
  if(event.key==="Escape"&&!event.defaultPrevented&&event.target.tagName!=="SELECT")clearSelection();
});
for(const kind of Object.keys(kinds)){
  relationLabel($("guide"),kind);
  relationLabel($("flowGuide"),kind);
}
new ResizeObserver(draw).observe($("bands"));
new ResizeObserver(drawNeighborhood).observe($("network"));
new ResizeObserver(drawPhaseFlow).observe($("flowBands"));
$("byPhase").onclick=()=>switchDiagram("phase");
$("byRole").onclick=()=>switchDiagram("role");
$("findCurrent").onclick=()=>$("related-"+selected)?.scrollIntoView({block:"center"});
readDiagramParam();
loadData().catch(()=>{
  $("updated").textContent="ロードマップを取得できませんでした。";
  $("updated").classList.add("error");
});
