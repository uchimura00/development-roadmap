"use strict";
const $ = id => document.getElementById(id);
const svg = $("roadmap");
const board = "https://github.com/users/uchimura00/projects/5";
const palette = {
  Done:["done","✓","完了"],"In progress":["doing","●","進行中"],
  "In review":["review","◈","レビュー中"],Ready:["ready","◇","着手可"],
  Backlog:["backlog","○","未着手"],Unknown:["unknown","?","状態未設定"],empty:["empty","–","未登録"]
};
let nodes, phases, selected, width, edgeLayer, boxLayer;
function add(parent,tag,cls,txt){
  const e=document.createElement(tag);
  e.className=cls; e.textContent=txt;
  parent.append(e);
  return e;
}
function badge(parent,status,suffix=""){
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
function statusLine(parent,n,compact=false){
 const b=add(parent,"button","line "+palette[n.status][0]+(selected===n.id?" active":""),n.name);
 if(!compact)badge(b,n.status,n.total>1?" · "+(n.counts.Done||0)+"/"+n.total:"");
 b.onclick=()=>inspect(n.id);
}
function counters(){
 const all=aggregate(nodes.values()),count=sum(Object.values(all));
 $("ratio").textContent="完了 "+(all.Done||0)+" / "+count+" 件";
 add($("ratio"),"strong","",Math.round(100*(all.Done||0)/Math.max(1,count))+"%");
 $("legend").replaceChildren();
 for(const s of Object.keys(palette))if(s!=="Unknown"||all[s])badge($("legend"),s,s==="empty"?"":" "+(all[s]||0));
 $("phases").replaceChildren(); $("table").replaceChildren();
 phases.forEach((p,i)=>{
   const group=[...nodes.values()].filter(n=>n.p===i);
   const totals=aggregate(group),total=sum(Object.values(totals));
   const block=add($("phases"),"div","phase",""),line=add(block,"div","info",p);
   add(line,"span","minor",(totals.Done||0)+"/"+total);
   const track=add(block,"div","track","");
   for(const [s,[cls]] of Object.entries(palette))if(totals[s]){
     const seg=add(track,"span",cls,"");
     seg.style.width=100*totals[s]/total+"%";
   }
   add($("table"),"h3","",p);
   group.forEach(n=>statusLine($("table"),n));
 });
}
function details(){
 const n=nodes.get(selected);
 $("work").replaceChildren();
 const active=[...nodes.values()].filter(t=>t.counts["In progress"]);
 for(const t of active)statusLine($("work"),t,true);
 if(!active.length)add($("work"),"p","minor","進行中のカードはありません");
 const area=$("selection");area.replaceChildren();
 add(area,"div","minor",phases[n.p]);
 add(area,"h2","",n.name);
 const numbers=add(area,"div","counts","");
 if(!n.total)badge(numbers,"empty");
 for(const [s,count] of Object.entries(n.counts))badge(numbers,s," "+count);
 add(area,"p","",n.out);
 const anchor=add(area,"a","","関連カードをカンバンで開く ↗");
 anchor.href=board+"?filterQuery="+encodeURIComponent('成果物:"'+n.name+'"');
 anchor.target="_blank";anchor.rel="noopener";
 const prev=Object.entries(n.refs);
 if(prev.length)add(area,"h3","","参照する成果物");
 for(const [key,info] of prev){
    const source=nodes.get(key);
    const button=add(area,"button","ref",source.name+"　");
    badge(button,source.status);
    add(button,"small","",info);
    button.onclick=()=>inspect(key);
 }
 if(n.uses.length)add(area,"h3","","この成果物を使う工程");
 for(const key of n.uses)statusLine(area,nodes.get(key));
}
function inspect(id){
 selected=id;
 details();draw();
 document.querySelector(".detail").classList.add("open");
 document.querySelector(".detail").scrollTop=0;
}
function box(n,x,y,w,h,title,font){
 const [tone,icon,status]=palette[n.status];
 const g=elem("g",{class:"node "+tone,role:"button",tabindex:0,"aria-label":n.name+" "+status,"aria-pressed":selected===n.id},boxLayer);
 if(selected===n.id)elem("rect",{x:x-w/2-4,y:y-h/2-4,width:w+8,height:h+8,rx:12,class:"ring"},g);
 elem("rect",{x:x-w/2,y:y-h/2,width:w,height:h,rx:9,class:"box"},g);
 textAt(g,x,y-10,title,Math.min(font,(w-7)/title.length),"name");
 textAt(g,x,y+10,icon+" "+status+(n.total>1?" "+(n.counts.Done||0)+"/"+n.total:""),11.5,"status");
 g.onclick=()=>inspect(n.id);
 g.onkeydown=e=>{
   if(["Enter"," "].includes(e.key)){
     e.preventDefault();inspect(n.id);
     if(matchMedia("(max-width:940px)").matches)$("close").focus();
     else svg.querySelector('[aria-pressed="true"]').focus();
   }
 };
}
const elem=(tag,attrs,parent,text)=>{
 const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
 for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));
 if(text)n.textContent=text;
 parent.append(n);return n;
};
function textAt(parent,x,y,txt,size,cls,anchor="middle"){
 elem("text",{x,y:y+size*.34,"text-anchor":anchor,"font-size":size,class:cls},parent,txt);
}
function route(points,type,arrows=true){
 const props={class:"connector",d:"M"+points.map(p=>p.join(",")).join(" L")};
 if(type==="optional")props["stroke-dasharray"]="4 3";
 if(arrows)props["marker-end"]="url(#df-tip)";
 if(type==="both")props["marker-start"]="url(#df-tip)";
 elem("path",props,edgeLayer);
}
const layout=[
 ["plan",0,0,"進行計画"],["poc",4,0,"技術検証"],["dev",1,12,"実装"],["test",2,12,"実機試験"],["ship",3,12,"発表・提出"],
 ["raw",2,0,"企画・聞き取り"],
 ["limits",0,1,"制約・前提条件"],["goal",2,1,"目的・対象範囲"],["existing",4,1,"既存の外部API"],
 ["quality",0,2,"非機能要件"],["flow",2,2,"利用シナリオ"],["external",4,2,"外部連携要件"],
 ["accept",0,3,"受入条件"],["fn",1,3,"機能一覧・機能要件"],["data",2,3,"データ要件"],["choice",4,3,"方式選定"],
 ["security",0,4,"権限設計"],["arch",3,4,"システム構成図"],
 ["spec",1,5,"機能仕様書"],["erd",2,5,"概念ER図"],["if",4,5,"外部連携仕様書"],
 ["screens",0,6,"画面一覧"],["state",1,6,"状態遷移図"],["ops",4,6,"運用・障害対応"],
 ["nav",0,7,"画面遷移図"],["api",3,7,"自システムAPI"],
 ["wire",0,8,"ワイヤーフレーム"],["ui",1,8,"UIデザイン"],["logical",2,8,"論理ER図"],["module",3,8,"モジュール設計"],
 ["screen",1,9,"画面仕様書"],["db",2,9,"テーブル定義"],["adapter",4,9,"連携・再送設計"],
 ["view",0,10,"画面内部設計"],["auth",1,10,"認証・認可詳細"],["proc",2,10,"処理詳細設計"],["monitor",4,10,"監視・復旧手順"],
 ["seq",2,11,"内部シーケンス図"],["handler",3,11,"API内部処理"]
];
function overview(){
 const step=width/5,bw=step-22,fs=width<800?12:14;
 const h=52,sy=86,top=36;
 const px=i=>step*(i+.5),py=j=>top+j*sy;
 const pos={};
 for(const [k,i,j,name] of layout){
  const x=px(i),y=py(j),n=nodes.get(k);
  pos[k]={x,y};box(n,x,y,bw,h,name,fs);
 }
 function edge(a,b,from="B",to="T",via=[],start=0,end=0){
  const port=(k,side,shift)=>{
    const {x,y}=pos[k];
    if(side==="B"||side==="T")return [x+shift*bw,y+(side==="T"?-1:1)*h/2];
    return [x+(side==="L"?-1:1)*bw/2,y+shift*h];
  };
  const v=port(a,from,start),w=port(b,to,end);
  const points=[v,...via.map(([i,j])=>[i==="s"?v[0]:i==="t"?w[0]:px(i),j==="s"?v[1]:j==="t"?w[1]:py(j)]),w];
  const src=nodes.get(a), dst=nodes.get(b);
  const type=Object.hasOwn(src.refs,b)?"both":(["existing","external","if","api","adapter"].includes(a)||a==="security"&&b==="screens")?"optional":"direct";
  route(points,type);
  if(src.status==="Done"&&dst.status==="Done")edgeLayer.lastChild.classList.add("finished");
  if([a,b].includes(selected))edgeLayer.lastChild.classList.add("linked");
 }
 const bend=(a,b,j,start=0,end=0)=>edge(a,b,"B","T",[["s",j],["t",j]],start,end);
 const across=(a,b)=>edge(a,b,pos[a].x<pos[b].x?"R":"L",pos[a].x<pos[b].x?"L":"R");
 edge("raw","goal");
 bend("raw","limits",.48,-.26);
 edge("goal","quality","B","T",[["s",1.5],["t",1.5]],-.24);
 edge("limits","choice","B","T",[["s",1.37],[3.22,1.37],[3.22,2.5],["t",2.5]],.27,-.27);
 edge("goal","flow");
 edge("existing","external");
 across("flow","external");
 bend("flow","fn",2.5,-.26);
 edge("flow","data");
 edge("quality","accept");
 across("fn","accept");
 edge("external","choice");
 edge("fn","choice","B","L",[["s",3.45],[2.5,3.45],[2.5,"t"]],.25);
 bend("fn","security",3.59,-.25);
 bend("choice","arch",3.56);
 edge("fn","spec");
 bend("security","spec",4.51,.25,-.28);
 edge("data","erd");
 across("spec","erd");
 bend("arch","if",4.5,.2);
 edge("security","screens","B","T",[],0,0);
 bend("spec","screens",5.42,-.24,.28);
 edge("spec","state");
 edge("if","screens","B","R",[["s",5.59],[.5,5.59],[.5,"t"]],.2);
 edge("arch","ops","B","L",[["s",4.6],[3.5,4.6],[3.5,"t"]],-.22);
 edge("screens","nav");
 edge("nav","wire");
 across("wire","ui");
 edge("state","ui");
 edge("ui","screen");
 edge("erd","logical");

 edge("if","api","L","T",[["t","s"]]);
 edge("screen","api","T","L",[["s",8.5],[1.5,8.5],[1.5,7.46],[2.5,7.46],[2.5,"t"]],.28);
 edge("api","module");
 across("logical","module");
 edge("logical","db");
 bend("module","adapter",8.5,.2);
 bend("module","proc",9.57,-.15,.27);
 edge("db","proc");
 bend("screen","view",9.5,-.15);
 edge("logical","auth","B","T",[["s",8.63],[1.5,8.63],[1.5,9.48],["t",9.48]],-.29,.14);
 edge("ops","monitor","B","T",[["s",6.52],[4.48,6.52],[4.48,9.48],["t",9.48]],.18,.26);
 edge("adapter","monitor");
 edge("proc","seq");
 bend("proc","handler",10.5,.25);
 edge("api","handler","R","T",[[3.5,"s"],[3.5,10.45],["t",10.45]],0,.27);
 edge("plan","limits");
 edge("existing","poc","T","B");
 bend("seq","dev",11.5);
 across("dev","test");
 across("test","ship");
 return py(12)+h/2+10;
}

function draw(){
 width=svg.clientWidth;
 if(!width)return;
 svg.replaceChildren();
 const defs=elem("defs",{},svg);
 const tip=elem("marker",{id:"df-tip",markerWidth:7,markerHeight:8,refX:5.3,refY:4,orient:"auto-start-reverse",markerUnits:"userSpaceOnUse"},defs);
 elem("path",{d:"M0,1 L5.3,4 L0,7",class:"connector"},tip);
 edgeLayer=elem("g",{"aria-hidden":"true"},svg);
 boxLayer=elem("g",{},svg);
 const height=overview();
 svg.setAttribute("height",height);
 svg.setAttribute("viewBox","0 0 "+width+" "+height);
}
function switchMode(list){
 $("graph").setAttribute("aria-pressed",String(!list));
 $("list").setAttribute("aria-pressed",String(list));
 $("table").hidden=!list;$("visual").hidden=list;
 if(!list)draw();
}
async function loadData(){
 const get=async url=>{
   const r=await fetch(url,{cache:"no-store"});
   if(!r.ok)throw Error("Load error");
   return r.json();
 };
 const [model,progress]=await Promise.all([get("map.json"),get("progress.json")]);
 phases=model.phases;
 nodes=new Map(model.nodes.map(n=>[n.id,n]));
 for(const n of nodes.values()){
   n.counts=progress.counts[n.id]||{};
   n.total=sum(Object.values(n.counts));n.status=summarize(n.counts);
   n.uses=model.nodes.filter(t=>Object.hasOwn(t.refs,n.id)).map(t=>t.id);
 }
 const time=new Date(progress.updated);
 const stale=Date.now()-time.getTime()>2*3600000;
 $("updated").classList.toggle("error",stale);
 $("updated").textContent="取得 "+time.toLocaleString("ja-JP",{timeZone:"Asia/Tokyo",dateStyle:"medium",timeStyle:"short"})+" JST"+(stale?"　更新遅延":"");
 if(!selected)selected=model.nodes.find(n=>n.status==="In progress"&&n.id==="choice")?.id||model.nodes.find(n=>n.status==="In progress")?.id||"screens";
 counters();details();draw();
}
function refresh(){
 loadData().catch(()=>{
   $("updated").textContent="最新の進捗を取得できません。GitHub Projects で確認してください。";
   $("updated").classList.add("error");
 });
}
$("graph").onclick=()=>switchMode(false);
$("list").onclick=()=>switchMode(true);
$("close").onclick=()=>document.querySelector(".detail").classList.remove("open");
document.addEventListener("keydown",e=>{if(e.key==="Escape")$("close").click()});
new ResizeObserver(()=>{if(nodes&&width!==svg.clientWidth)draw()}).observe(svg);
refresh();
setInterval(refresh,5*60*1000);
