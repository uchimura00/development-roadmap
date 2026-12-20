const {test}=require("node:test");
const assert=require("node:assert/strict");
const {applyProgress}=require("../public/model.js");

const data=()=>new Map([["a",{id:"a",refs:{}}],["b",{id:"b",refs:{a:""}}],
  ["c",{id:"c",refs:{b:""}}],["d",{id:"d",refs:{b:""}}]]);
const snapshot={counts:{a:{Done:1},b:{Done:1},c:{Done:1},d:{Done:1}},
  revisions:{a:4,b:3,c:1,d:2},impacts:{c:{b:{result:"unaffected"}}}};

test("a decision covers one pair, not the whole dependency chain",()=>{
  const nodes=data();
  applyProgress(nodes,snapshot);
  assert.deepEqual(nodes.get("c").checks,[{id:"a",newer:true}]);
  assert.deepEqual(nodes.get("d").checks,[{id:"b",newer:true}]);
  applyProgress(nodes,{...snapshot,impacts:{}});
  assert.deepEqual(nodes.get("c").checks,[{id:"b",newer:true}]);
});
test("a documented change request stays visible and a decision cannot hide unfinished prerequisites",()=>{
  const nodes=data();
  applyProgress(nodes,{...snapshot,revisions:{a:1,b:1,c:3},impacts:{c:{b:{result:"action"}}}});
  assert.deepEqual(nodes.get("c").checks,[{id:"b",newer:true}]);
  applyProgress(nodes,{...snapshot,counts:{...snapshot.counts,b:{Backlog:1}}});
  assert.deepEqual(nodes.get("c").checks,[{id:"b",newer:false}]);
  applyProgress(nodes,null);
  assert.deepEqual(nodes.get("c").impacts,{});
});
