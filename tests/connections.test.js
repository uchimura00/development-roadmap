const {test}=require("node:test");
const assert=require("node:assert/strict");
const {routeEdges,visibleEdges}=require("../public/connections.js");
const {nodes,arrows,groups}=require("../public/generic.json");
const tasks=new Map(nodes.map(n=>[n.id,{...n,uses:nodes.filter(t=>n.id in t.refs).map(t=>t.id)}]));

function endpoints(mask){
  const out=new Map();
  groups.forEach((g,i)=>g.rows.flat().forEach(id=>out.set(id,mask & 1<<i?id:"toggle-"+g.id)));
  return out;
}

test("all 128 fold patterns retain inter-group links and fold internal loops",()=>{
  for(let mask=0;mask<128;mask++){
    const point=endpoints(mask);
    const edges=visibleEdges(tasks,arrows,point,"screens");
    assert.ok(edges.every(e=>e.from!==e.to));
    const links=new Set(edges.map(e=>e.from+":"+e.to));
    for(const [a,b] of arrows){
      if(point.get(a)===point.get(b))continue;
      assert.ok(links.has(point.get(a)+":"+point.get(b))||
        tasks.get(b).kinds[a]==="mutual"&&links.has(point.get(b)+":"+point.get(a)),a+" -> "+b);
    }
  }
});
test("selecting a task includes links beyond the simplified arrow set",()=>{
  for(const id of tasks.keys()){
    const edges=visibleEdges(tasks,arrows,endpoints(127),id);
    const linked=edges.filter(e=>e.linked).flatMap(e=>[e.source,e.target]);
    const n=tasks.get(id);
    for(const neighbor of [...Object.keys(n.refs),...n.uses])assert.ok(linked.includes(neighbor),id+" / "+neighbor);
  }
});
test("cross-group arrows start and end on visible elements in narrow and wide layouts",()=>{
  for(const width of [320,880]){
    for(const mask of [0,1,7,65,127]){
      const point=endpoints(mask), boxes=new Map();
      let top=0;
      groups.forEach((g,i)=>{
        const open=Boolean(mask & 1<<i);
        const rows=open?(width<500?g.rows.flat().map(id=>[id]):g.rows):[["toggle-"+g.id]];
        for(const row of rows){
          const size=(width-60)/row.length;
          row.forEach((id,j)=>{
            const left=40+size*j,right=left+size-20;
            boxes.set(id,{left,right,x:(left+right)/2,top,bottom:top+90,y:top+45,header:!open,group:g.id});
          });
          top+=130;
        }
        top+=100;
      });
      const routes=routeEdges(visibleEdges(tasks,arrows,point,"screens"),boxes,width,24);
      for(const {d,u,v} of routes){
        assert.doesNotMatch(d,/NaN|Infinity|undefined/);
        let x,y;
        for(const seg of d.matchAll(/([MLVH])([^MLVH]+)/g)){
          const values=seg[2].split(" ").map(Number);
          if(seg[1]==="H")x=values[0];
          else if(seg[1]==="V")y=values[0];
          else [x,y]=values;
          assert.ok(x>=0&&x<=width,d);
          if(seg[1]==="M")assert.ok(x===u.left||x===u.right||y===u.top||y===u.bottom);
        }
        assert.ok(x===v.left||x===v.right||y===v.top||y===v.bottom);
      }
    }
  }
});
