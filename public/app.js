"use strict";
const $ = id => document.getElementById(id);
const svg = $("links");
const project = new URLSearchParams(location.search).get("project");
const profile = roadmaps.find(r=>r.id===project) || roadmaps[0];
const tracked = Boolean(profile.progress);
function configureView(){
  document.title="開発ロードマップ | "+profile.name;
  for(const entry of roadmaps){
    const link=add($("profiles"),"a","",entry.name);
    link.href=entry===roadmaps[0]?"./":"?project="+encodeURIComponent(entry.id);
    if(entry===profile)link.setAttribute("aria-current","page");
  }
  if(profile.board){
    $("board").href=profile.board;
    $("board").hidden=false;
  }
  for(const id of ["now","legend","syncInfo"])$(id).hidden=!tracked;
  if(!tracked)$("updated").textContent="成果物ごとに、作業の内容と参照する情報を確認できます。必要な項目を選んで使ってください。";
}
const palette = {
  Done:["done","✓","完了"],"In progress":["doing","●","進行中"],
  "In review":["review","◈","レビュー中"],Ready:["ready","◇","着手可"],
  Backlog:["backlog","○","未着手"],Unknown:["unknown","?","状態未設定"],empty:["empty","–","未登録"]
};
let nodes, phases, selected, groups, byTask, arrows, mode = "graph";
const opened = new Set();
const labels = {graph:"visual", focus:"relations", list:"table"};
const step = i => String(i+1).padStart(2,"0");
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
function summarize(counts){
  const total=sum(Object.values(counts));
  if(!total)return "empty";
  if(counts.Done===total)return "Done";
  return ["In progress","In review","Ready","Backlog","Unknown"].find(s=>counts[s])||"Unknown";
}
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
  const b=add(parent,"button","line "+palette[n.status][0],n.name);
  b.dataset.key=n.id;
  if(!compact)badge(b,n.status,n.total>1?" · "+(n.counts.Done||0)+"/"+n.total:"");
  warning(b,n);
  b.onclick=()=>inspect(n.id,true);
}
function counters(){
  const all=aggregate(nodes.values()),count=sum(Object.values(all));
  if(tracked){
    $("ratio").textContent="完了 "+(all.Done||0)+" / "+count+" 件";
    add($("ratio"),"strong","",Math.round(100*(all.Done||0)/Math.max(1,count))+"%");
  }
  else $("ratio").textContent=groups.length+" 成果物　"+nodes.size+" タスク";
  $("legend").replaceChildren();
  for(const s of Object.keys(palette))if(all[s])badge($("legend"),s," "+all[s]);
  if([...nodes.values()].some(n=>!n.total))badge($("legend"),"empty");
  $("phases").replaceChildren(); $("table").replaceChildren();
  phases.forEach((p,i)=>{
    const group=[...nodes.values()].filter(n=>n.p===i);
    const totals=aggregate(group),total=sum(Object.values(totals));
    const block=add($("phases"),"button","phase p"+i,""),line=add(block,"span","info",p);
    block.onclick=()=>{
      switchMode("list");
      $("list-"+i).scrollIntoView({block:"start"});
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
  add(head,"strong","",n.name);
  badge(head,n.status);
  add(b,"small","",byTask.get(n.id).name+"　"+reason);
  b.onclick=()=>inspect(n.id,true);
}
function relationships(parent,n,reverse=false){
  const keys=reverse?n.uses:Object.keys(n.refs);
  const side=add(parent,"div","side","");
  const text=reverse?"このタスクの利用先":"参照元と必要な情報";
  add(side,"h3","",text+"　"+keys.length);
  if(!keys.length)add(side,"p","minor",reverse?"このタスクを参照する作業はありません。":"参照元はありません。");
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
      const b=add(box,"button","jump",nodes.get(item.id).name);
      b.onclick=()=>inspect(item.id,true);
    }
  }
  add(box,"small","",newer.length?"影響を確認したら、対応するIssueの本文に確認結果を追記してください。":"参照元が確定したら、内容を照合してください。");
}
function details(){
  const n=nodes.get(selected),area=$("selection");
  area.replaceChildren();
  renderJumps(n);
  add(area,"div","phaseName p"+n.p,phases[n.p]+"　/　"+byTask.get(n.id).name);
  add(area,"h2","",n.name);
  const numbers=add(area,"div","counts","");
  if(!n.total)badge(numbers,"empty");
  for(const [s,count] of Object.entries(n.counts))badge(numbers,s," "+count);
  warning(numbers,n);
  add(area,"p","",n.out);
  checks(area,n);
  if(profile.board){
    const anchor=add(area,"a","","関連カードをカンバンで開く ↗");
    anchor.href=profile.board+"?filterQuery="+encodeURIComponent('タスク:"'+n.name+'"');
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
function highlight(){
  const n=nodes.get(selected);
  document.querySelectorAll("[data-key]").forEach(button=>{
    const id=button.dataset.key;
    button.setAttribute("aria-pressed",String(id===selected));
    button.classList.toggle("related",n.uses.includes(id)||Object.hasOwn(n.refs,id));
  });
  for(const path of svg.querySelectorAll("path[data-source]")){
    path.classList.toggle("linked",[path.dataset.source,path.dataset.target].includes(selected));
  }
}
const mobile=()=>matchMedia("(max-width:940px)").matches;
function locate(){
  if(mode==="graph")reveal(selected);
  const target=$(labels[mode]).querySelector('[aria-pressed="true"]');
  if(target)target.scrollIntoView({block:"nearest",inline:"nearest"});
}
function inspect(id,jump=false){
  selected=id;
  details();
  // Moving the link list can shift rows without changing the total height.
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
    if(mobile())$("close").focus({preventScroll:true});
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
function updateToggles(){
  $("expand").disabled=opened.size===groups.length;
  $("collapse").disabled=opened.size===0;
}
function setOpen(id,open){
  if(open)opened.add(id);
  else opened.delete(id);
  $("toggle-"+id).setAttribute("aria-expanded",String(open));
  $("tasks-"+id).hidden=!open;
}
function toggleAll(open){
  for(const g of groups)setOpen(g.id,open);
  updateToggles();
  draw();
}
function reveal(id){
  const group=byTask.get(id);
  if(opened.has(group.id))return;
  setOpen(group.id,true);
  updateToggles();
  draw();
}
function renderTask(row,n){
  const b=add(row,"button","node "+(tracked?palette[n.status][0]:"general"),"");
  b.dataset.key=n.id;
  b.id="node-"+n.id;
  add(b,"span","phase-label",phases[n.p]);
  add(b,"span","name",n.name);
  if(tracked){
    const status=add(b,"span","status","");
    badge(status,n.status,n.total>1?" "+(n.counts.Done||0)+"/"+n.total:"");
    warning(status,n);
  }
  if(n.checks.some(c=>c.newer))b.classList.add("recheck");
  add(b,"span","connections","参照元 "+Object.keys(n.refs).length+"　利用先 "+n.uses.length);
  b.onclick=()=>inspect(n.id);
}
function renderBandTitle(band,g){
  const tasks=g.rows.flat().map(id=>nodes.get(id));
  const totals=aggregate(tasks),total=sum(Object.values(totals));
  const title=add(band,"h3","","");
  const toggle=add(title,"button","groupToggle","");
  toggle.id="toggle-"+g.id;
  toggle.setAttribute("aria-controls","tasks-"+g.id);
  toggle.onclick=()=>{
    setOpen(g.id,!opened.has(g.id));
    updateToggles();
    draw();
  };
  const label=add(toggle,"span","groupName",g.name);
  const names=[...new Set(tasks.map(t=>t.p))].sort((a,b)=>a-b).map(p=>phases[p]);
  add(label,"span","minor",names.join(" ・ "));
  if(!tracked){
    add(toggle,"span","groupProgress",tasks.length+" タスク");
    return;
  }
  const progress=add(toggle,"span","groupProgress","完了 "+(totals.Done||0)+" / "+total);
  const bar=add(progress,"span","track","");
  if(totals.Done)add(bar,"span","done","").style.width=100*totals.Done/total+"%";
}
function renderBands(){
  const area=$("bands");
  area.replaceChildren();
  for(const g of groups){
    const band=add(area,"section","band","");
    renderBandTitle(band,g);
    const content=add(band,"div","tasks","");
    content.id="tasks-"+g.id;
    const grid=add(content,"div","grid","");
    for(const ids of g.rows){
      const row=add(grid,"div","row cols"+ids.length,"");
      for(const id of ids)renderTask(row,nodes.get(id));
    }
    setOpen(g.id,opened.has(g.id));
  }
  updateToggles();
}
function renderJumps(n){
  document.querySelector(".jumps")?.remove();
  const group=byTask.get(n.id);
  const panel=add($("tasks-"+group.id),"div","jumps","");
  add(panel,"strong","","「"+n.name+"」の関連タスク");
  for(const reverse of [false,true]){
    const sections=relationshipGroups(n,nodes,reverse);
    if(!sections.length)continue;
    const row=add(panel,"div","jumpRow","");
    add(row,"span","minor",reverse?"利用先":"参照元");
    const links=add(row,"div","jumpLinks","");
    for(const [kind,items] of sections){
      for(const {node,reason} of items){
        const link=add(links,"button","jumpTask "+kind,"");
        const target=byTask.get(node.id);
        if(target!==group)add(link,"span","minor",target.name+" / ");
        add(link,"span","",node.name);
        link.title=kinds[kind]+"　"+reason;
        link.onclick=()=>{
          inspect(node.id,true);
          if(!mobile())$("node-"+node.id).focus({preventScroll:true});
        };
      }
    }
  }
}
function element(tag,props,parent){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [key,v] of Object.entries(props))el.setAttribute(key,v);
  parent.append(el);
  return el;
}
// Leave space for distinct arrowheads where multiple inputs enter the same card.
function inputPorts(rects){
  const inputs=new Map();
  for(const [a,b] of arrows){
    const u=rects.get(a),v=rects.get(b);
    if(!u||!v||v.row!==u.row+1)continue;
    if(!inputs.has(b))inputs.set(b,[]);
    inputs.get(b).push({id:a,x:u.x});
  }
  for(const [id,links] of inputs){
    const r=rects.get(id);
    links.sort((a,b)=>a.x-b.x);
    const straight=links.findIndex(l=>Math.abs(l.x-r.x)<1);
    const center=straight<0?(links.length-1)/2:straight;
    r.ports=new Map(links.map((l,i)=>[l.id,r.x+(i-center)*18]));
  }
}
function connector(a,b,rects){
  const u=rects.get(a),v=rects.get(b);
  if(!u||!v)return;
  const kind=nodes.get(b).kinds[a]||"base";
  const same=Math.abs(u.y-v.y)<2;
  let path;
  if(same){
    if(v.left<u.right||v.left-u.right>60)return;
    path="M"+u.right+" "+u.y+" H"+v.left;
  }else{
    const gap=v.top-u.bottom;
    const endX=v.ports?.get(a);
    if(gap<0||endX===undefined)return;
    const level = u.x>v.x ? 0.29 : 0.71;
    const mid=u.bottom+gap*level;
    path="M"+u.x+" "+u.bottom+" V"+mid+" H"+endX+" V"+v.top;
  }
  const attrs={d:path,class:"connector "+kind,"data-source":a,"data-target":b,
    "marker-end":"url(#arrow-"+kind+")"};
  if(kind==="mutual")attrs["marker-start"]="url(#arrow-mutual)";
  if(kind==="decision")attrs["marker-start"]="url(#diamond)";
  element("path",attrs,svg);
}
function draw(){
  if(!nodes||mode!=="graph")return;
  const bounds=svg.getBoundingClientRect();
  if(!bounds.width)return;
  const rects=new Map();
  for(const id of nodes.keys()){
    if(!opened.has(byTask.get(id).id))continue;
    const r=$("node-"+id).getBoundingClientRect();
    const left=r.left-bounds.left,top=r.top-bounds.top;
    rects.set(id,{left,top,x:left+r.width/2,y:top+r.height/2,right:left+r.width,bottom:top+r.height});
  }
  // Breakpoints can split a row into multiple lines.
  const tops=[...new Set([...rects.values()].map(r=>Math.round(r.top)))].sort((a,b)=>a-b);
  for(const r of rects.values())r.row=tops.indexOf(Math.round(r.top));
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
  inputPorts(rects);
  for(const [a,b] of arrows)connector(a,b,rects);
  highlight();
}
async function loadData(){
 const get=async url=>{
   const r=await fetch(url,{cache:"no-store"});
   if(!r.ok)throw Error("Load error");
   return r.json();
 };
 const [model,progress]=await Promise.all([get(profile.map),tracked?get(profile.progress):{counts:{}}]);
 phases=model.phases;groups=model.groups;
 nodes=new Map(model.nodes.map(n=>[n.id,n]));
 byTask=indexGroups(groups,nodes);
 arrows=localArrows(model.arrows,byTask);
 for(const n of nodes.values()){
   n.counts=progress.counts[n.id]||{};
   n.revision=progress.revisions?.[n.id]||0;
   n.total=sum(Object.values(n.counts));n.status=summarize(n.counts);
   n.uses=model.nodes.filter(t=>Object.hasOwn(t.refs,n.id)).map(t=>t.id);
 }
 for(const n of nodes.values())n.checks=reviewReasons(n,nodes);
 $("updated").classList.remove("error");
 if(tracked){
   const time=new Date(progress.updated);
   $("updated").textContent="進捗の最終変更 "+time.toLocaleString("ja-JP",{timeZone:"Asia/Tokyo",dateStyle:"medium",timeStyle:"short"})+" JST";
 }
 if(!nodes.has(selected)){
   selected=model.nodes.find(n=>n.status==="In progress")?.id||model.nodes[0].id;
   opened.add(byTask.get(selected).id);
 }
 const key=document.activeElement?.dataset.key,control=document.activeElement?.id;
 counters();if(tracked)workList();renderBands();details();draw();highlight();
 if(control?.startsWith("toggle-"))$(control)?.focus({preventScroll:true});
 if(key)$(labels[mode]).querySelector('[data-key="'+key+'"]')?.focus({preventScroll:true});
}
function refresh(){
 loadData().catch(()=>{
   $("updated").textContent=tracked?"最新の進捗を取得できません。GitHub Projects で確認してください。":"ロードマップを取得できませんでした。";
   $("updated").classList.add("error");
 });
}
for(const button of Object.keys(labels))$(button).onclick=()=>switchMode(button);
$("expand").onclick=()=>toggleAll(true);
$("collapse").onclick=()=>toggleAll(false);
$("close").onclick=()=>{
  document.querySelector(".detail").classList.remove("open");
  $(labels[mode]).querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
};
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&mobile())$("close").click()});
for(const kind of Object.keys(kinds))relationLabel($("guide"),kind);
new ResizeObserver(draw).observe($("bands"));
configureView();
refresh();
if(tracked)setInterval(refresh,5*60*1000);
