"use strict";
// Each rank compares the last observed update of two tasks, without publishing issue history.
function reviewReasons(node, nodes) {
  if (node.status !== "Done") return [];
  const seen = new Set([node.id]);
  const reasons = [];
  function visit(target) {
    for (const id of Object.keys(target.refs)) {
      const optional = target.requiredRefs && !target.requiredRefs.includes(id);
      // A newer conditional input merits a check, but is never a mandatory blocker.
      const result=node.impacts?.[id]?.result;
      const action=result==="action";
      if (optional && (target.kinds[id]!=="conditional" || (!action&&nodes.get(id).revision<=node.revision))) continue;
      if (seen.has(id)) continue;
      seen.add(id);
      const source = nodes.get(id);
      const pending=!optional&&!["Done","empty"].includes(source.status);
      const newer=action||(!result && source.revision>node.revision);
      if (newer || pending) {
        const reason={id, newer};
        if(optional)reason.conditional=true;
        reasons.push(reason);
      } else if (source.status === "Done") {
        visit(source);
      }
    }
  }
  visit(node);
  return reasons.sort((a,b)=>Number(b.newer)-Number(a.newer));
}

const kinds = {start:"着手時",base:"着手・確定時",decision:"確定時",conditional:"条件付き",mutual:"相互参照"};

function relationshipGroups(node, nodes, reverse=false) {
  const groups = new Map(Object.keys(kinds).map(kind=>[kind,[]]));
  for (const id of reverse ? node.uses : Object.keys(node.refs)) {
    const other = nodes.get(id);
    const [source,target] = reverse ? [node,other] : [other,node];
    const kind = target.kinds[source.id] || "base";
    groups.get(kind).push({node:other, reason:target.refs[source.id]});
  }
  return [...groups].filter(([,items])=>items.length);
}

// The same deliverable can span multiple phases. Its position is not a dependency.
function indexGroups(groups, nodes) {
  const byTask = new Map();
  for (const group of groups) {
    for (const id of group.rows.flat()) {
      const node=nodes.get(id);
      if (!node || node.gate || (node.deliverables && !node.deliverables.includes(group.id))) {
        throw new Error("Invalid group membership");
      }
      const prior=byTask.get(id);
      if (prior && (!node.deliverables || prior.id === group.id)) throw new Error("Invalid group membership");
      byTask.set(id, prior ? {name:prior.name+"・"+group.name} : group);
    }
  }
  for (const [id,node] of nodes) {
    if (node.gate) byTask.set(id, {name:"工程判定"});
  }
  if (nodes.size !== byTask.size) throw new Error("Missing task");
  return byTask;
}

// A URL may select a configured project, never an arbitrary progress URL.
function projectFor(projects,id){
  if(id===null)return projects[0];
  return projects.find(p=>p.id===id);
}

function taskRole(selected,id){
  if(!selected)return "";
  if(selected.id===id)return "current";
  const source=Object.hasOwn(selected.refs,id);
  const target=selected.uses.includes(id);
  if(source&&target)return "both";
  return source?"source":target?"target":"";
}

// Preserve the overview's columns even when a whole row has only one related task.
function phaseLayout(rows,selected){
  return rows.map(phase=>phase
    .map(row=>row.map(id=>taskRole(selected,id)?id:null))
    .filter(row=>row.some(Boolean)));
}

function progressTotals(group){
  const totals={};
  let undecided=0,excluded=0,total=0;
  for(const n of group){
    const scope=n.assessment?.applicability;
    for(const [status,count] of Object.entries(n.counts)){
      if(scope==="undecided")undecided+=count;
      else if(scope==="not-applicable")excluded+=count;
      else {
        totals[status]=(totals[status]||0)+count;
        total+=count;
      }
    }
  }
  return {totals,total,undecided,excluded};
}

function summarize(counts){
  const total=Object.values(counts).reduce((sum,count)=>sum+count,0);
  if(!total)return "empty";
  if(counts.Done===total)return "Done";
  return ["In progress","In review","Ready","Backlog","Unknown"].find(s=>counts[s])||"Unknown";
}

function applyProgress(nodes,progress){
  for(const n of nodes.values()){
    n.assessment=progress?.assessments?.[n.id];
    n.issues=progress?.issues?.[n.id]||[];
    n.documents=(n.deliverables||[]).filter(id=>progress?.documents?.[id])
      .map(id=>({id,path:progress.documents[id]}));
    n.counts=progress?.counts[n.id]||{};
    n.revision=progress?.revisions?.[n.id]||0;
    n.version=progress?.versions?.[n.id];
    n.impacts=progress?.impacts?.[n.id]||{};
    n.total=Object.values(n.counts).reduce((sum,count)=>sum+count,0);
    n.status=summarize(n.counts);
  }
  for(const n of nodes.values())n.checks=reviewReasons(n,nodes);
}

function judgment(row){
  if(!row)return "";
  if(row.applicability==="not-applicable")return "対象外";
  if(row.applicability==="undecided")return "適用未判定";
  if(row.confirmed)return "確定済み";
  if(row.canFinalize)return "確定可能";
  if(!row.canStart)return "着手保留";
  return row.draftAvailable?"確定保留":"着手可能";
}

function groupedReasons(pairs){
  const map=new Map();
  for(const [id,code] of pairs){
    if(!map.has(code))map.set(code,[]);
    map.get(code).push(id);
  }
  return [...map];
}

if (typeof module !== "undefined") module.exports = {phaseLayout,taskRole,reviewReasons,relationshipGroups,indexGroups,projectFor,applyProgress,judgment,groupedReasons,progressTotals};
