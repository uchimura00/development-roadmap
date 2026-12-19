const { test } = require("node:test");
const assert = require("node:assert/strict");
const {reviewReasons,relationshipGroups,indexGroups,projectFor,applyProgress} = require("../public/model.js");
const model = require("../public/generic.json");

function inspect(id, changes) {
  const fixture = {wire:["screens"],screens:["choice"],choice:[],screen:["api"],api:["screen"]};
  const nodes = new Map(Object.entries(fixture).map(([id,refs])=>
    [id,{id,refs:Object.fromEntries(refs.map(source=>[source,"reason"])),status:"empty",revision:0}]));
  for(const [key,[status,revision]] of Object.entries(changes)) {
    Object.assign(nodes.get(key),{status,revision});
  }
  return reviewReasons(nodes.get(id),nodes);
}

test("a newer upstream decision flags finished wireframes until checked",()=>{
  const state={wire:["Done",1],screens:["Done",0],choice:["Done",2]};
  assert.deepEqual(inspect("wire",state),[{id:"choice",newer:true}]);
  state.wire=["Done",3];
  assert.deepEqual(inspect("wire",state),[]);
});
test("unfinished inputs and new changes are distinct",()=>{
  const state={choice:["In progress",0],screens:["Done",0]};
  assert.deepEqual(inspect("screens",state),[{id:"choice",newer:false}]);
  state.screens=["Ready",0];
  assert.deepEqual(inspect("screens",state),[]);
});
test("mutual dependencies do not loop or flag the selected card",()=>{
  assert.deepEqual(inspect("screen",{screen:["Done",0],api:["Done",0]}),[]);
});

test("both directions group related cards once in legend order and keep their reasons",()=>{
  const nodes = new Map(model.nodes.map(n=>[n.id,{...n,uses:[]}]));
  for(const n of nodes.values()){
    for(const id of Object.keys(n.refs))nodes.get(id).uses.push(n.id);
  }
  const order = ["start","base","decision","conditional","mutual"];
  for(const n of nodes.values()){
    for(const reverse of [false,true]){
      const groups = relationshipGroups(n,nodes,reverse);
      const ids = reverse ? n.uses : Object.keys(n.refs);
      const expected = ids.map(id=>{
        const target = reverse ? nodes.get(id) : n;
        const source = reverse ? n.id : id;
        return [target.kinds[source] || "base",id,target.refs[source]];
      });
      expected.sort(([a],[b])=>order.indexOf(a)-order.indexOf(b));
      assert.deepEqual(groups.map(([kind])=>kind),[...new Set(expected.map(([kind])=>kind))]);
      assert.deepEqual(groups.flatMap(([kind,items])=>items.map(i=>[kind,i.node.id,i.reason])),expected);
    }
  }
});

test("multi-document tasks appear once and gates have no deliverable",()=>{
  const nodes=new Map(model.nodes.map(n=>[n.id,n]));
  const names=indexGroups(model.groups,nodes);
  assert.equal(names.size,55);
  assert.equal(names.get("P01").name,"企画書・調査・検証記録");
  assert.equal(names.get("G02").name,"工程判定");
});

test("unconfirmed conditional inputs do not count as mandatory blockers",()=>{
  const nodes=new Map(model.nodes.map(n=>[n.id,{...n}]));
  applyProgress(nodes,{counts:{R04:{Done:1},R03:{Done:1},R09:{Ready:1},R02:{Backlog:1}}});
  assert.deepEqual(nodes.get("R04").checks,[{id:"R02",newer:false}]);
  applyProgress(nodes,{counts:{R04:{Done:1},R09:{Ready:1}},revisions:{R09:2,R04:1}});
  assert.deepEqual(nodes.get("R04").checks,[{id:"R09",newer:true,conditional:true}]);
});

test("groups reject undeclared duplicate membership",()=>{
  const nodes = new Map([["a",{}],["b",{}],["c",{}]]);
  const groups = [{id:"one",rows:[["a"],["b"]]},{id:"two",rows:[["c"]]}];
  const byTask = indexGroups(groups,nodes);
  assert.equal(byTask.get("c"),groups[1]);
  assert.throws(()=>indexGroups(groups.slice(0,1),nodes),/Missing/);
  assert.throws(()=>indexGroups([...groups,groups[0]],nodes),/Invalid/);
});

test("only configured progress sources can overlay the generic diagram",()=>{
  const projects=[{id:"other"},{id:"graduation"}];
  assert.equal(projectFor(projects,null),projects[0]);
  assert.equal(projectFor(projects,"graduation"),projects[1]);
  assert.equal(projectFor(projects,"other"),projects[0]);
  assert.equal(projectFor(projects,"general"),undefined);
  assert.equal(projectFor(projects,"https://unknown.invalid"),undefined);
});

test("switching projects or hiding progress clears old counts, warnings and revisions",()=>{
  const nodes=new Map([["a",{id:"a",refs:{}}],["b",{id:"b",refs:{a:"input"}}]]);
  applyProgress(nodes,{counts:{a:{Ready:1,Done:2},b:{Done:1}},revisions:{a:2,b:1}});
  assert.equal(nodes.get("a").total,3);
  assert.equal(nodes.get("a").status,"Ready");
  assert.deepEqual(nodes.get("b").checks,[{id:"a",newer:true}]);
  applyProgress(nodes,{counts:{b:{"In progress":1}}});
  assert.equal(nodes.get("a").total,0);
  assert.equal(nodes.get("a").revision,0);
  assert.equal(nodes.get("a").status,"empty");
  assert.deepEqual(nodes.get("b").checks,[]);
  applyProgress(nodes,null);
  assert.equal(nodes.get("b").status,"empty");
  assert.deepEqual(nodes.get("b").counts,{});
});
