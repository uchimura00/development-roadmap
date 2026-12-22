const {test}=require("node:test");
const assert=require("node:assert/strict");
const {applyProgress,judgment,groupedReasons,relationshipGroups,progressTotals}=require("../public/model.js");

test("count applicable issues while separating excluded and undecided",()=>{
  const data=[
    {assessment:{applicability:"undecided"}, counts:{Done:1,Backlog:2}},
    {assessment:{applicability:"not-applicable"}, counts:{Done:2}},
    {assessment:{applicability:"applicable"}, counts:{Done:2,Backlog:1}},
    {counts:{Ready:1}}
  ];
  assert.deepEqual(progressTotals(data),{total:4,totals:{Done:2,Backlog:1,Ready:1},excluded:2,undecided:3});
  assert.equal(progressTotals(data.slice(0,2)).total,0);
});
const model=require("../public/generic.json");

test("board completion and confirmation remain independent across project switches",()=>{
  const n={id:"P01",deliverables:["DOC-01"],refs:{}};
  const nodes=new Map([[n.id,n]]);
  applyProgress(nodes,{counts:{P01:{Done:1}},issues:{P01:[{number:10,pulls:[21]}]},
    documents:{"DOC-01":"docs/plan.md"},assessments:{P01:{canStart:true,draftAvailable:true}}});
  assert.equal(n.status,"Done");
  assert.equal(judgment(n.assessment),"確定保留");
  assert.equal(n.issues[0].pulls[0],21);
  assert.equal(n.documents[0].path,"docs/plan.md");
  applyProgress(nodes,null);
  assert.equal(judgment(n.assessment),"");
  assert.deepEqual(n.issues,[]);
  assert.deepEqual(n.documents,[]);
});

test("applicability precedes judgment and readiness does not imply confirmation",()=>{
  assert.equal(judgment({applicability:"undecided"}),"適用未判定");
  assert.equal(judgment({applicability:"not-applicable"}),"対象外");
  assert.equal(judgment({canStart:false}),"着手保留");
  assert.equal(judgment({canStart:true}),"着手可能");
  assert.equal(judgment({canStart:true,canFinalize:true}),"確定可能");
  assert.equal(judgment({confirmed:true}),"確定済み");
  assert.deepEqual(groupedReasons([["R01","revision"],["R03","revision"]]),[["revision",["R01","R03"]]]);
});

test("each diagram includes all and only direct sources and uses, including reciprocal links",()=>{
  const nodes=new Map(model.nodes.map(n=>[n.id,{...n,uses:model.nodes.filter(t=>n.id in t.refs).map(t=>t.id)}]));
  for(const n of nodes.values()){
    for(const reverse of [false,true]){
      const actual=relationshipGroups(n,nodes,reverse).flatMap(([,items])=>items.map(item=>item.node.id));
      const expected=reverse?n.uses:Object.keys(n.refs);
      assert.deepEqual(actual.sort(),[...expected].sort());
    }
  }
});
