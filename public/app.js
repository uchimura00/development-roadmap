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
  "In review":["review","◈","レビュー中"],Ready:["ready","◇","着手可"],
  Backlog:["backlog","○","未着手"],Unknown:["unknown","?","状態未設定"],empty:["empty","–","Issueなし"]
};
let nodes, phases, selected=null, rows, groups, byTask, arrows, mode = "graph";
const labels = {graph:"visual", focus:"relations", list:"table"};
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
  if(!compact)add(b,"span","roleLabel","");
  if(!compact)badge(b,n.status,n.total>1?" · "+(n.counts.Done||0)+"/"+n.total:"");
  warning(b,n);
  b.onclick=()=>inspect(n.id,true);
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
  $("phases").replaceChildren(); $("table").replaceChildren();
  phases.forEach((p,i)=>{
    const group=[...nodes.values()].filter(n=>n.p===i);
    const totals=aggregate(group),total=sum(Object.values(totals));
    const block=add($("phases"),"button","phase p"+i,""),line=add(block,"span","info",p);
    block.onclick=()=>{
      clearSelection();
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
    panel.open=newer.length>0;
    for(const n of check)statusLine(panel,n,true);
  }
}
function relationLabel(parent,kind){
  const tag=add(parent,"span",(parent.id==="guide"?"":"tag ")+kind,"");
  const icon=element("svg",{class:"relation-icon",viewBox:"0 0 32 12","aria-hidden":"true"},tag);
  element("path",{class:"stem",d:"M2,6 H28"},icon);
  element("path",{d:"M25,2 L32,6 L25,10 Z"},icon);
  if(kind==="mutual")element("path",{d:"M7,2 L0,6 L7,10 Z"},icon);
  if(kind==="decision")element("path",{d:"M0,6 L5,1 L10,6 L5,11 Z"},icon);
  tag.append(kinds[kind]);
}
function reference(parent,n,reason,kind){
  const b=add(parent,"button","ref","");
  const head=add(b,"span","refhead","");
  if(kind)relationLabel(head,kind);
  add(head,"strong","",n.id+"　"+n.name);
  badge(head,n.status);
  add(b,"small","",byTask.get(n.id).name+"\n"+reason);
  b.onclick=()=>inspect(n.id,true);
}
function relationships(parent,n,reverse=false){
  const keys=reverse?n.uses:Object.keys(n.refs);
  const side=add(parent,"div","side","");
  const text=reverse?"利用先":"参照元と必要な情報";
  add(side,"h3","",text+"　"+keys.length);
  if(!keys.length)add(side,"p","minor",reverse?"この項目を参照する作業はありません。":"参照元はありません。");
  for(const [kind,items] of relationshipGroups(n,nodes,reverse)){
    if(mode!=="focus"){
      for(const item of items)reference(side,item.node,item.reason,kind);
      continue;
    }
    const group=add(side,"div","refgroup "+kind,"");
    const title=add(group,"h4","","");
    relationLabel(title,kind);
    add(title,"span","group-count",items.length+" 件");
    for(const item of items)reference(group,item.node,item.reason);
  }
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
      b.onclick=()=>inspect(item.id,true);
    }
  }
  add(box,"small","",newer.length?"変更不要なら、このタスクのIssue本文に確認結果を追記してください。修正した場合は、PR本文に「Refs #番号」を書いてマージすると再判定されます。":"参照元が確定したら、内容を照合してください。");
}
function details(){
  const n=nodes.get(selected),area=$("selection");
  area.replaceChildren();
  $("close").hidden=!n;
  $("focus").disabled=!n;
  if(!n){
    $("relations").replaceChildren();
    add(area,"h2","","タスクの詳細");
    add(area,"p","","タスクを選ぶと、参照元と利用先を確認できます。");
    return;
  }
  add(area,"div","phaseName p"+n.p,phases[n.p]+"　/　"+byTask.get(n.id).name);
  add(area,"h2","",n.id+"　"+n.name);
  const numbers=add(area,"div","counts","");
  if(!n.total)badge(numbers,"empty");
  for(const [s,count] of Object.entries(n.counts))badge(numbers,s," "+count);
  warning(numbers,n);
  add(area,"p","",n.out);
  if(n.when)add(area,"p","minor","適用条件　"+n.when);
  if(n.approval)add(area,"p","minor","承認が必要です。判断者・対象版・根拠・結果を記録します。");
  const criteria=add(area,"details","criteria","");
  add(criteria,"summary","",n.gate?"工程の完了条件":"タスクの完了条件");
  const list=add(criteria,"ul","","");
  for(const text of n.criteria)add(list,"li","",text);
  checks(area,n);
  if(tracked&&profile?.board&&n.total){
    const anchor=add(area,"a","","関連カードをカンバンで開く ↗");
    anchor.href=profile.board+"?filterQuery="+encodeURIComponent((n.gate?'工程判定':'タスク')+':"'+n.name+'"');
    anchor.target="_blank";anchor.rel="noopener";
  }
  if(mode==="focus"){
    const focus=$("relations");
    focus.replaceChildren();
    const current=add(focus,"div","current p"+n.p,"");
    add(current,"span","phaseName",phases[n.p]+"　/　"+byTask.get(n.id).name);
    add(current,"h2","",n.name);
    badge(current,n.status);
    add(current,"p","",n.out);
    add(current,"button","action","全体図で位置を見る").onclick=()=>switchMode("graph");
    checks(current,n);
    const cols=add(focus,"div","columns","");
    relationships(cols,n);relationships(cols,n,true);
    add(area,"button","action","全体図で位置を見る").onclick=()=>switchMode("graph");
  }else{
    add(area,"button","action","前後の関係をすべて見る →").onclick=()=>switchMode("focus");
    relationships(area,n);relationships(area,n,true);
  }
}
const roleNames={current:"選択中",source:"参照元",target:"利用先",both:"参照元・利用先"};
function highlight(){
  const n=nodes.get(selected);
  $("bands").classList.toggle("hasSelection",Boolean(n));
  document.querySelectorAll("[data-key]").forEach(button=>{
    const id=button.dataset.key;
    button.setAttribute("aria-pressed",String(id===selected));
    const role=taskRole(n,id);
    if(role)button.dataset.role=role;
    else delete button.dataset.role;
    const label=button.querySelector(".roleLabel");
    if(label)label.textContent=roleNames[role]||"";
  });
  for(const path of svg.querySelectorAll("path[data-source]")){
    path.classList.toggle("linked",[path.dataset.source,path.dataset.target].includes(selected));
  }
}
const mobile=()=>matchMedia("(max-width:940px)").matches;
function locate(){
  const target=$(labels[mode]).querySelector('[aria-pressed="true"]');
  if(target)target.scrollIntoView({block:"nearest",inline:"nearest"});
}
function clearSelection(restoreFocus=false){
  if(!selected)return;
  const previous=selected;
  selected=null;
  const url=new URL(location.href);
  url.searchParams.delete("node");
  history.replaceState(null,"",url);
  document.querySelector(".detail").classList.remove("open");
  if(mode==="focus")switchMode("graph");
  else{
    details();
    if(mode==="graph")draw();
    else highlight();
  }
  if(restoreFocus)$(labels[mode]).querySelector('[data-key="'+previous+'"]')?.focus({preventScroll:true});
}
function keepTaskVisible(detail){
  const target=$(labels[mode]).querySelector('[aria-pressed="true"]');
  if(!target)return;
  const rect=target.getBoundingClientRect();
  const available=detail.getBoundingClientRect().top;
  if(rect.top<16||rect.bottom>available-12){
    window.scrollBy(0,rect.top-Math.max(16,(available-rect.height)/2));
  }
}
function inspect(id,jump=false){
  selected=id;
  const url=new URL(location.href);
  url.searchParams.set("node",id);
  history.replaceState(null,"",url);
  details();
  if(mode==="graph")draw();
  else highlight();
  const detail=document.querySelector(".detail");
  detail.scrollTop=0;
  document.querySelector("aside").scrollTop=0;
  if(mode==="focus"){
    $("relations").scrollIntoView({block:"start"});
  }else{
    if(jump)locate();
    detail.classList.add("open");
    if(mobile()){
      keepTaskVisible(detail);
      $("close").focus({preventScroll:true});
    }
  }
}
function switchMode(next){
  mode=next;
  for(const [button,area] of Object.entries(labels)){
    $(button).setAttribute("aria-pressed",String(next===button));
    $(area).hidden=next!==button;
  }
  document.querySelector(".reading").hidden=mode!=="graph";
  document.querySelector(".detail").classList.remove("open");
  details();highlight();
  if(mode==="graph")draw();
  if(mode==="focus")$("relations").scrollIntoView({block:"start"});
  else locate();
}
function renderTask(row,n){
  const b=add(row,"button","node "+(tracked?palette[n.status][0]:"general"),"");
  b.dataset.key=n.id;
  b.id="node-"+n.id;
  add(b,"span","roleLabel","");
  if(n.gate)b.classList.add("gate");
  add(b,"span","deliverable",n.id+"　"+byTask.get(n.id).name+(n.when?"　条件付き":""));
  add(b,"span","name",n.name);
  if(tracked){
    const status=add(b,"span","status","");
    badge(status,n.status,n.total>1?" "+(n.counts.Done||0)+"/"+n.total:"");
    warning(status,n);
  }
  if(n.checks.some(c=>c.newer))b.classList.add("recheck");
  b.onclick=()=>inspect(n.id);
}
function renderBands(){
  const area=$("bands");
  area.replaceChildren();
  rows.forEach((phaseRows,i)=>{
    const band=add(area,"section","band","");
    band.id="graph-"+i;
    const title=add(band,"h3","","");
    add(title,"span","number",step(i));
    add(title,"span","",phases[i]);
    const keys=phaseRows.flat(),gates=keys.filter(id=>nodes.get(id).gate).length;
    add(title,"span","minor",(keys.length-gates)+" タスク"+(gates?" ＋ 工程判定":""));
    const grid=add(band,"div","grid","");
    for(const ids of phaseRows){
      const row=add(grid,"div","row","");
      for(const id of ids)renderTask(row,nodes.get(id));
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
  if(!nodes||mode!=="graph")return;
  const bounds=svg.getBoundingClientRect();
  if(!bounds.width)return;
  const boxes=measureGraph(nodes,bounds);
  const edges=visibleEdges(nodes,arrows,selected);
  const gutter=$("bands").getBoundingClientRect().left-bounds.left;
  svg.replaceChildren();
  const defs=element("defs",{},svg);
  for(const kind of Object.keys(kinds)){
    const marker=element("marker",{id:"arrow-"+kind,class:kind,markerWidth:9,markerHeight:9,
      refX:7,refY:4,orient:"auto-start-reverse",markerUnits:"userSpaceOnUse"},defs);
    element("path",{d:"M0,0 L7,4 L0,8 Z"},marker);
  }
  const diamond=element("marker",{id:"diamond",class:"decision",markerWidth:9,markerHeight:9,
    refX:8,refY:4,orient:"auto-start-reverse",markerUnits:"userSpaceOnUse"},defs);
  element("path",{d:"M0,4 L4,0 L8,4 L4,8 Z"},diamond);
  for(const edge of routeEdges(edges,boxes,bounds.width,gutter)){
    const {d,kind,source,target}=edge;
    const attrs={d,class:"connector "+kind,"data-source":source,"data-target":target,
      "marker-end":"url(#arrow-"+kind+")"};
    if(kind==="mutual")attrs["marker-start"]="url(#arrow-mutual)";
    if(kind==="decision")attrs["marker-start"]="url(#diamond)";
    const path=element("path",attrs,svg);
    element("title",{},path).textContent=nodes.get(source).name+" → "+nodes.get(target).name;
  }
  highlight();
}
async function getJSON(url){
  const response=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(12000)});
  if(!response.ok)throw Error("Load error");
  return response.json();
}

function renderProgress(progress,message,error=false){
  const x=window.scrollX,y=window.scrollY;
  const sidebar=document.querySelector("aside"),detail=document.querySelector(".detail");
  const sideTop=sidebar.scrollTop,detailTop=detail.scrollTop;
  const key=document.activeElement?.dataset.key;
  tracked=Boolean(progress);
  applyProgress(nodes,progress);
  configureView();
  $("updated").classList.toggle("error",error);
  $("updated").textContent=message;
  counters();workList();renderBands();details();draw();highlight();
  if(key)$(labels[mode]).querySelector('[data-key="'+key+'"]')?.focus({preventScroll:true});
  sidebar.scrollTop=sideTop;
  detail.scrollTop=detailTop;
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
  const initial=new URLSearchParams(location.search).get("node");
  if(nodes.has(initial))inspect(initial,true);
  setInterval(()=>{if(profile)refresh()},5*60*1000);
}
for(const button of Object.keys(labels))$(button).onclick=()=>{if(nodes)switchMode(button)};
$("close").onclick=()=>clearSelection(true);
document.addEventListener("click",event=>{
  if(!selected||event.target.closest("button,a,select,label,summary,.current"))return;
  if(!window.getSelection()?.isCollapsed)return;
  clearSelection();
});
document.addEventListener("keydown",event=>{
  if(event.key==="Escape"&&!event.defaultPrevented&&event.target.tagName!=="SELECT")clearSelection(true);
});
for(const kind of Object.keys(kinds))relationLabel($("guide"),kind);
new ResizeObserver(draw).observe($("bands"));
loadData().catch(()=>{
  $("updated").textContent="ロードマップを取得できませんでした。";
  $("updated").classList.add("error");
});
