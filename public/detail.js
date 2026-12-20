"use strict";
const reasonText={
  applicability:"このタスクを適用するか決める",
  draft:"参照できる草案を用意する",
  "own-draft":"このタスクの成果を判定記録に登録する",
  condition:"この依存条件が適用されるか確認する",
  "source-applicability":"対象外または未判定の参照元を確認する",
  confirmed:"参照元の成果を確定する",
  revision:"参照元の現行版と照合し、確認した版を記録する",
  approval:"承認を取得して記録する",
  build:"対象ビルドを指定して照合する",
  criteria:"完了条件を満たしたか確認して記録する",
  decision:"承認または見送りの判断を記録する",
  evidence:"対象の要求を裏付ける検証条件と結果を確認する",
  events:"対象となる事象を登録する",
  "event-open":"未処置の事象に対応する"
};

function judgmentLabel(parent,n){
  const label=judgment(n.assessment);
  if(!label)return;
  const icon=n.assessment.confirmed?"✓":n.assessment.canStart?"◇":"–";
  const tag=add(parent,"span","judgment",icon+" "+label);
  tag.title="共通定義の判定（全要求）";
}

function external(parent,text,href){
  const anchor=add(parent,"a","resource",text+" ↗");
  anchor.href=href;
  anchor.target="_blank";
  anchor.rel="noopener noreferrer";
}

function resources(parent,n){
  if(!profile?.board||!tracked)return;
  const box=add(parent,"div","resources","");
  const root="https://github.com/"+profile.repository;
  const board=profile.board+"?filterQuery="+encodeURIComponent((n.gate?"工程判定":"タスク")+':"'+n.name+'"');
  if(n.issues.length){
    const rows=add(box,"div","issueRows","");
    if(n.issues.every(issue=>!issue.pulls.length))rows.classList.add("plain");
    for(const issue of n.issues){
      const line=add(rows,"div","issueLinks","");
      external(line,"Issue #"+issue.number,root+"/issues/"+issue.number);
      for(const pr of issue.pulls)external(line,"PR #"+pr,root+"/pull/"+pr);
    }
  }
  const more=add(box,"div","otherLinks","");
  for(const doc of n.documents){
    const name=groups.find(g=>g.id===doc.id).name;
    external(more,name,root+"/blob/main/"+doc.path.split("/").map(encodeURIComponent).join("/"));
  }
  if(n.total)external(more,"カンバン",board);
  if(n.assessment)external(more,"判定記録",root+"/blob/main/.github/roadmap/state.json");
  if(n.issues.length||n.documents.length)add(box,"p","minor","非公開のリンク先を開くには閲覧権限が必要です。");
}

function showReasons(container,n,stage){
  const a=n.assessment;
  const start=stage==="start",ready=start?a.canStart:a.canFinalize;
  const block=add(container,"section","stage","");
  const heading=add(block,"h3","",start?"着手":"確定");
  const state=ready?"可能":"保留";
  add(heading,"span",ready?"passed":"held",!start&&a.confirmed?"済み":state);
  if(ready){
    add(block,"p","",start?"着手に必要な前提が揃っています。":
      a.confirmed?"完了条件と確定記録を確認できました。":"確定条件が揃いました。確定記録を確認してください。");
    return;
  }
  if(!start&&!a.canStart)add(block,"p","minor","着手の保留理由も解消する必要があります。");
  const reasons=groupedReasons(start?a.startBlockers:a.finalizeBlockers);
  for(const [code,ids] of reasons){
    const row=add(block,"div","reason","");
    add(row,"span","",reasonText[code]);
    const others=ids.filter(id=>id!==n.id);
    if(!others.length)continue;
    const links=add(row,"div","reasonSources","");
    for(const id of others){
      const link=add(links,"button","sourceLink",id+" "+nodes.get(id).name);
      link.onclick=()=>inspect(id);
    }
  }
}

function assessmentPanel(area,n){
  const a=n.assessment;
  if(!a)return;
  const section=add(area,"section","assessment","");
  const title=add(section,"div","sectionHeading","");
  add(title,"h2","","共通定義の判定");
  judgmentLabel(title,n);
  add(title,"span","minor",$("version").textContent+" · 全要求を対象");
  if(a.applicability!=="applicable"){
    add(section,"p","",a.applicability==="undecided"?
      "この案件で実施するか決まっていません。適用条件を確認してください。":
      "この案件の実施対象から外れています。");
    return;
  }
  const stages=add(section,"div","stages","");
  showReasons(stages,n,"start");
  showReasons(stages,n,"finalize");
}

function renderDetail(n){
  const area=$("selection");
  area.replaceChildren();
  const head=add(area,"div","taskHead","");
  const intro=add(head,"div","intro","");
  add(intro,"div","breadcrumb",phases[n.p]+"　/　"+byTask.get(n.id).name);
  const title=add(intro,"h1","",n.id+"　"+n.name);
  title.id="taskTitle";
  title.tabIndex=-1;
  add(intro,"p","outcome",n.out);
  if(tracked){
    const line=add(intro,"div","counts","");
    add(line,"span","minor","カンバン");
    if(!n.total)badge(line,"empty");
    for(const [s,count] of Object.entries(n.counts))badge(line,s,n.total>1?" "+count+" 件":"");
    warning(line,n);
  }
  resources(head,n);
  checks(area,n);
  impactPanel(area,n);
  assessmentPanel(area,n);
  if(n.when)add(area,"p","qualifier","適用条件　"+n.when);
  if(n.approval)add(area,"p","qualifier","工程の承認が必要です。判断者・対象版・根拠・結果を記録します。");
  const criteria=add(area,"details","criteria","");
  criteria.dataset.section=n.id;
  add(criteria,"summary","",(n.gate?"工程":"タスク")+"の完了条件　"+n.criteria.length+" 件");
  const list=add(criteria,"ul","","");
  for(const text of n.criteria)add(list,"li","",text);
  neighborhood(n);
  renderPhaseFlow(n);
  showDiagram();
}

function neighborCard(side,item,kind){
  const n=item.node;
  const card=add(side,"div","neighbor "+kind,"");
  card.dataset.neighbor=n.id;
  card.dataset.role=side.id==="sources"?"source":"target";
  card.dataset.kind=kind;
  const button=add(card,"button","visit","");
  add(button,"span","taskCode",n.id);
  add(button,"span","neighborName",n.name);
  button.onclick=()=>inspect(n.id);
  const bottom=add(card,"div","neighborInfo","");
  badge(bottom,n.status);
  judgmentLabel(bottom,n);
  const detail=add(bottom,"details","dependency","");
  detail.dataset.section=side.id+n.id;
  add(detail,"summary","","条件").setAttribute("aria-label",n.id+" の依存条件");
  add(detail,"p","",item.reason);
}

function neighborGroup(n,reverse){
  const side=$(reverse?"targets":"sources");
  side.replaceChildren();
  const count=reverse?n.uses.length:Object.keys(n.refs).length;
  const label=reverse?"利用先":"参照元";
  const heading=add(side,"h3","",label);
  add(heading,"span","minor",count+" 件");
  if(!count)add(side,"p","minor",label+"はありません。");
  for(const [kind,items] of relationshipGroups(n,nodes,reverse)){
    const group=add(side,"div","kindLabel","");
    relationLabel(group,kind);
    for(const item of items)neighborCard(side,item,kind);
  }
}

function neighborhood(n){
  neighborGroup(n,false);
  neighborGroup(n,true);
  const subject=$("subject");
  subject.replaceChildren();
  const focus=add(subject,"div","focusTask","");
  add(focus,"div","taskCode","選択中　"+n.id);
  add(focus,"strong","",n.name);
  const summary=add(focus,"div","counts","");
  badge(summary,n.status);
  judgmentLabel(summary,n);
}

function point(box,bounds,side,offset=.5){
  return [box[side]-bounds.left,box.top-bounds.top+box.height*offset];
}

function routeDirect(source,target,vertical,reverse){
  const [x1,y1]=source,[x2,y2]=target;
  if(vertical){
    const lane=reverse?Math.max(x1,x2)+13:Math.min(x1,x2)-13;
    return "M"+source+" H"+lane+" V"+y2+" H"+x2;
  }
  const gap=(x2-x1)*.48;
  return "M"+source+" C"+[x1+gap,y1,x2-gap,y2,x2,y2].join(" ");
}

function drawNeighborhood(){
  const svg=$("directLinks"),bounds=svg.getBoundingClientRect();
  if(!bounds.width||!selected)return;
  const center=$("subject").firstElementChild.getBoundingClientRect();
  const vertical=$("sources").getBoundingClientRect().bottom<=center.top;
  svg.replaceChildren();
  const defs=element("defs",{},svg);
  for(const kind of Object.keys(kinds)){
    const marker=element("marker",{id:"end-"+kind,class:kind,markerWidth:9,markerHeight:9,
      refX:7,refY:4,orient:"auto-start-reverse",markerUnits:"userSpaceOnUse"},defs);
    element("path",{d:"M0,0 L7,4 L0,8 Z"},marker);
  }
  for(const reverse of [false,true]){
    const cards=$(reverse?"targets":"sources").querySelectorAll(".neighbor");
    cards.forEach((card,i)=>{
      const {kind,neighbor}=card.dataset;
      const current=point(center,bounds,reverse?"right":"left",vertical ? .5 : (i+1)/(cards.length+1));
      const other=point(card.getBoundingClientRect(),bounds,vertical===reverse?"right":"left");
      const [start,end]=reverse?[current,other]:[other,current];
      const attrs={d:routeDirect(start,end,vertical,reverse),class:"connector "+kind,
        "data-source":reverse?selected:neighbor,"data-target":reverse?neighbor:selected,
        "marker-end":"url(#end-"+kind+")"};
      if(kind==="mutual")attrs["marker-start"]="url(#end-mutual)";
      element("path",attrs,svg);
    });
  }
}

let diagramMode="phase";
function readDiagramParam(){
  diagramMode=new URLSearchParams(location.search).get("diagram")==="role"?"role":"phase";
}

function setDiagramParam(url){
  if(diagramMode==="role")url.searchParams.set("diagram","role");
  else url.searchParams.delete("diagram");
}

function showDiagram(){
  const phase=diagramMode==="phase";
  $("byPhase").setAttribute("aria-pressed",String(phase));
  $("byRole").setAttribute("aria-pressed",String(!phase));
  $("phaseFlow").hidden=!phase;
  $("network").hidden=phase;
  $("roleHelp").hidden=phase;
  if(phase)drawPhaseFlow();
  else drawNeighborhood();
}

function switchDiagram(mode){
  diagramMode=mode;
  const url=new URL(location.href);
  setDiagramParam(url);
  history.replaceState(history.state,"",url);
  showDiagram();
}

const roleNames={source:"参照元",target:"利用先",both:"参照元・利用先",current:"選択中"};
function decorateFlowCard(card,n){
  const current=nodes.get(selected);
  const role=taskRole(current,n.id);
  card.dataset.role=role;
  const title=card.querySelector(".deliverable");
  const roleLabel=add(title,"span","flowRole",roleNames[role]);
  title.prepend(roleLabel);
  if(role==="current"){
    card.setAttribute("aria-current","true");
    return;
  }
  const detail=add(card,"details","flowConditions","");
  detail.dataset.section="flow-"+current.id+"-"+n.id;
  card.onpointerenter=()=>traceFlow(n.id);
  card.onpointerleave=()=>traceFlow();
  card.onfocusin=()=>traceFlow(n.id);
  card.onfocusout=()=>traceFlow();
  detail.ontoggle=()=>traceFlow();
  add(detail,"summary","","条件").setAttribute("aria-label",n.id+" の依存条件");
  for(const [source,target] of [[n,current],[current,n]]){
    if(!Object.hasOwn(target.refs,source.id))continue;
    add(detail,"strong","",source.id+" → "+target.id);
    add(detail,"p","",target.refs[source.id]);
  }
}

function renderPhaseFlow(n){
  const count=Object.keys(n.refs).length;
  const counts=$("flowCount");
  counts.replaceChildren();
  for(const [role,total] of [["source",count],["target",n.uses.length]]){
    add(counts,"span","flowRole",roleNames[role]+" "+total+" 件").dataset.role=role;
  }
  $("findCurrent").textContent="選択中の "+n.id+" へ ↓";
  renderBands($("flowBands"),phaseLayout(rows,n));
}

function traceFlow(id){
  const focus=$("flowBands").querySelector(".node:focus-within");
  const expanded=$("flowBands").querySelector(".node:has(details[open])");
  const active=id||focus?.dataset.key||expanded?.dataset.key;
  for(const path of $("flowLinks").querySelectorAll(".connector")){
    path.classList.toggle("trace",path.dataset.source===active||path.dataset.target===active);
  }
}

function drawPhaseFlow(){
  if(!selected||$("phaseFlow").hidden||$("taskView").hidden)return;
  const current=nodes.get(selected);
  const subset=new Map([...nodes].filter(([id])=>taskRole(current,id)));
  drawBands($("flowLinks"),$("flowBands"),subset,visibleEdges(nodes,[],selected),"related-");
  traceFlow();
}
