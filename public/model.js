"use strict";
// Each rank compares the last observed update of two deliverables, without publishing issue history.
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

if (typeof module !== "undefined") module.exports = {reviewReasons};
