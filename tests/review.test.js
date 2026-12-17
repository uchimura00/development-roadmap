const { test } = require("node:test");
const assert = require("node:assert/strict");
const {reviewReasons,relationshipGroups,indexGroups,localArrows} = require("../public/model.js");
const model = require("../public/map.json");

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
  const order = ["base","decision","conditional","mutual"];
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

test("each task belongs to exactly one collapsible deliverable",()=>{
  const nodes = new Map([["a",{}],["b",{}],["c",{}]]);
  const groups = [{id:"one",rows:[["a"],["b"]]},{id:"two",rows:[["c"]]}];
  const byTask = indexGroups(groups,nodes);
  assert.equal(byTask.get("c"),groups[1]);
  assert.deepEqual(localArrows([["a","b"],["b","c"],["c","a"]],byTask),[["a","b"]]);
  assert.throws(()=>indexGroups(groups.slice(0,1),nodes),/Missing/);
  assert.throws(()=>indexGroups([...groups,groups[0]],nodes),/Invalid/);
});
