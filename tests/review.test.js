const { test } = require("node:test");
const assert = require("node:assert/strict");
const {reviewReasons} = require("../public/model.js");
const model = require("../public/map.json");

function inspect(id, changes) {
  const nodes = new Map(model.nodes.map(n=>[n.id,{...n,status:"empty",revision:0}]));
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
