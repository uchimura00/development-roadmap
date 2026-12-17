"use strict";
// Each rank compares the last observed update of two tasks, without publishing issue history.
function reviewReasons(node, nodes) {
  if (node.status !== "Done") return [];
  const seen = new Set([node.id]);
  const reasons = [];
  function visit(target) {
    for (const id of Object.keys(target.refs)) {
      if (seen.has(id)) continue;
      seen.add(id);
      const source = nodes.get(id);
      if (source.revision > node.revision || !["Done", "empty"].includes(source.status)) {
        reasons.push({id, newer:source.revision > node.revision});
      } else if (source.status === "Done") {
        visit(source);
      }
    }
  }
  visit(node);
  return reasons.sort((a,b)=>Number(b.newer)-Number(a.newer));
}

const kinds = {base:"前提",decision:"判断材料",conditional:"条件付き",mutual:"相互調整"};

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
      if (!nodes.has(id) || byTask.has(id)) throw new Error("Invalid group membership");
      byTask.set(id, group);
    }
  }
  if (nodes.size !== byTask.size) throw new Error("Missing task");
  return byTask;
}

function localArrows(arrows, byTask) {
  return arrows.filter(([a,b])=>byTask.get(a)===byTask.get(b));
}

if (typeof module !== "undefined") module.exports = {reviewReasons,relationshipGroups,indexGroups,localArrows};
