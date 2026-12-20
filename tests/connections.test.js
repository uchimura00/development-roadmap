const {test}=require("node:test");
const assert=require("node:assert/strict");
const {routeEdges,visibleEdges}=require("../public/connections.js");
const {nodes,arrows,rows}=require("../public/generic.json");
const tasks=new Map(nodes.map(n=>[n.id,{...n,uses:nodes.filter(t=>n.id in t.refs).map(t=>t.id)}]));

test("the overview includes every node with an actual dependency",()=>{
  const edges=visibleEdges(tasks,arrows);
  const links=new Set(edges.map(e=>e.source+":"+e.target));
  assert.deepEqual(new Set(edges.flatMap(e=>[e.source,e.target])),new Set([...tasks.values()].filter(n=>n.uses.length||Object.keys(n.refs).length).map(n=>n.id)));
  assert.equal(links.size,edges.length);
  for(const [a,b] of arrows){
    assert.ok(links.has(a+":"+b)||tasks.get(b).kinds[a]==="mutual"&&links.has(b+":"+a),a+" -> "+b);
  }
});

test("selecting a task highlights all its direct links and only those links",()=>{
  for(const [id,n] of tasks){
    const edges=visibleEdges(tasks,arrows,id);
    const linked=new Set();
    for(const e of edges){
      assert.equal(e.linked,e.source===id||e.target===id);
      if(e.linked)linked.add(e.source===id?e.target:e.source);
    }
    assert.deepEqual(linked,new Set([...Object.keys(n.refs),...n.uses]),id);
  }
});

function layout(width){
  const boxes=new Map();
  let top=0;
  rows.forEach((phase,group)=>{
    const lines=width<500?phase.flat().map(id=>[id]):phase;
    for(const row of lines){
      const size=(width-60)/row.length;
      row.forEach((id,j)=>{
        const left=40+size*j,right=left+size-20;
        boxes.set(id,{left,right,x:(left+right)/2,top,bottom:top+90,y:top+45,group});
      });
      top+=130;
    }
    top+=100;
  });
  return boxes;
}

function onBorder(x,y,box){
  return (x===box.left||x===box.right)&&y>=box.top&&y<=box.bottom||
    (y===box.top||y===box.bottom)&&x>=box.left&&x<=box.right;
}

test("arrows start and end on the correct task borders in narrow and wide layouts",()=>{
  for(const width of [320,880]){
    for(const id of tasks.keys()){
      const boxes=layout(width);
      const edges=visibleEdges(tasks,arrows,id);
      const routes=routeEdges(edges,boxes,width,24);
      assert.equal(routes.length,edges.length);
      for(const {d,source,target} of routes){
        assert.doesNotMatch(d,/NaN|Infinity|undefined/);
        let x,y;
        for(const seg of d.matchAll(/([MLVH])([^MLVH]+)/g)){
          const values=seg[2].split(" ").map(Number);
          if(seg[1]==="H")x=values[0];
          else if(seg[1]==="V")y=values[0];
          else [x,y]=values;
          assert.ok(x>=0&&x<=width,d);
          if(seg[1]==="M")assert.ok(onBorder(x,y,boxes.get(source)),d);
        }
        assert.ok(onBorder(x,y,boxes.get(target)),d);
      }
    }
  }
});

const {taskRole,phaseLayout}=require("../public/model.js");
test("task highlights distinguish sources, destinations and mutual links",()=>{
  const both=new Set();
  for(const [id,n] of tasks){
    assert.equal(taskRole(n,id),"current");
    for(const [other,t] of tasks){
      if(other===id)continue;
      const source=other in n.refs,target=id in t.refs;
      const expected=source&&target?"both":source?"source":target?"target":"";
      if(expected==="both")both.add(id);
      assert.equal(taskRole(n,other),expected,id+" / "+other);
    }
  }
  assert.ok(both.size);
});
test("clearing selection removes every task highlight and restores the main arrows",()=>{
  for(const id of tasks.keys())assert.equal(taskRole(null,id),"");
  const edges=visibleEdges(tasks,arrows,null);
  assert.ok(edges.every(e=>!e.linked));
  assert.deepEqual(edges,visibleEdges(tasks,arrows));
});

test("the phase view keeps the original phase, row order and column of every direct neighbor",()=>{
  for(const [id,n] of tasks){
    const view=phaseLayout(rows,n);
    const direct=new Set([id,...Object.keys(n.refs),...n.uses]);
    assert.deepEqual(view.flat(2).filter(Boolean),rows.flat(2).filter(key=>direct.has(key)));
    assert.equal(view.length,rows.length);
    view.forEach((phase,i)=>{
      for(const line of phase){
        assert.ok(line.some(Boolean));
        const source=rows[i].find(r=>r.includes(line.find(Boolean)));
        assert.deepEqual(line,source.map(key=>direct.has(key)?key:null));
      }
    });
  }
});

test("phase view arrows join only the selected card and direct neighbors on both layouts",()=>{
  for(const width of [320,1200]){
    for(const [id,n] of tasks){
      const all=layout(width);
      const boxes=new Map([...all].filter(([key])=>taskRole(n,key)));
      const paths=routeEdges(visibleEdges(tasks,[],id),boxes,width,30);
      const visited=new Set([id]);
      for(const {source,target,d} of paths){
        assert.ok(source===id||target===id);
        assert.ok(source in tasks.get(target).refs);
        assert.doesNotMatch(d,/NaN|undefined|Infinity/);
        visited.add(source);
        visited.add(target);
      }
      assert.deepEqual(visited,new Set(boxes.keys()));
    }
  }
});
