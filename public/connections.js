"use strict";

// Collapsing a deliverable projects each edge onto its header. Keep the
// original endpoints so a selected task can still highlight its own links.
function visibleEdges(nodes, arrows, endpoint, selected) {
  const edges=new Map();
  function connect(source,target){
    const from=endpoint.get(source),to=endpoint.get(target);
    if(from===to)return;
    const kind=nodes.get(target).kinds[source]||"base";
    const linked=selected===source||selected===target;
    const key=from+"→"+to;
    if(kind==="mutual" && edges.get(to+"→"+from)?.kind==="mutual")return;
    const prior=edges.get(key);
    if(!prior || linked && !prior.linked)
      edges.set(key,{source,target,from,to,kind,linked});
  }
  for(const [a,b] of arrows)connect(a,b);
  if(selected && endpoint.get(selected)===selected){
    const n=nodes.get(selected);
    for(const id of Object.keys(n.refs))connect(id,selected);
    for(const id of n.uses)connect(selected,id);
  }
  return [...edges.values()];
}

function measureGraph(groups,opened,bounds){
  const endpoint=new Map(),boxes=new Map();
  for(const group of groups){
    const open=opened.has(group.id);
    for(const id of group.rows.flat()){
      const visible=open?id:"toggle-"+group.id;
      endpoint.set(id,visible);
      if(boxes.has(visible))continue;
      const r=document.getElementById(open?"node-"+id:visible).getBoundingClientRect();
      const left=r.left-bounds.left,top=r.top-bounds.top;
      boxes.set(visible,{group:group.id,header:!open,left,top,
        right:left+r.width,bottom:top+r.height,x:left+r.width/2,y:top+r.height/2});
    }
  }
  return {endpoint,boxes};
}

function indexRows(boxes){
  const rows=new Map();
  for(const r of boxes.values()){
    const key=Math.round(r.top);
    if(!rows.has(key))rows.set(key,[]);
    rows.get(key).push(r);
  }
  [...rows.values()].sort((a,b)=>a[0].top-b[0].top).forEach((row,i)=>{
    row.sort((a,b)=>a.left-b.left);
    row.forEach((r,j)=>Object.assign(r,{row:i,first:j===0,last:j===row.length-1}));
  });
}

// Each long connection uses a lane outside the cards. Non-overlapping
// spans can share a lane. Put return paths on the opposite side if possible.
function assignLane(edge,lanes){
  const {u,v}=edge;
  const start=Math.min(u.top,v.top),end=Math.max(u.bottom,v.bottom);
  const choices=["left","right"].map(side=>{
    const outer=side==="left"?"first":"last";
    const lane=lanes[side].findIndex(stop=>stop<start);
    const index=lane<0?lanes[side].length:lane;
    const preferred=(side==="right")===(u.y<v.y);
    const cost=index+(!u[outer]+!v[outer])*3+(preferred?0:1);
    return {side,index,cost};
  });
  const {side,index}=choices.sort((a,b)=>a.cost-b.cost)[0];
  lanes[side][index]=end;
  edge.side=side;
  edge.lane=index;
}

function port(box,side,order){
  const name="ports-"+side;
  const list=box[name]??=[];
  const p={box,side,order};
  list.push(p);
  return p;
}

function locatePort(p){
  const {box:r,side}=p;
  const ports=r["ports-"+side];
  ports.sort((a,b)=>a.order-b.order);
  const horizontal=side==="top"||side==="bottom";
  const space=horizontal?r.right-r.left:r.bottom-r.top;
  const offset=(ports.indexOf(p)-(ports.length-1)/2)*Math.min(15,(space-24)/ports.length);
  return horizontal?[r.x+offset,r[side]]:[r[side],r.y+offset];
}

function ends(edge){
  const {u,v,side}=edge;
  if(side){
    const outer=side==="left"?"first":"last";
    const order=side==="left"?-1000+edge.lane:10000-edge.lane;
    edge.start=port(u,u[outer]?side:(u.y<v.y?"bottom":"top"),u[outer]?v.y:order);
    edge.finish=port(v,v[outer]?side:(u.y<v.y?"top":"bottom"),v[outer]?u.y:order);
  }else if(u.row===v.row){
    edge.start=port(u,u.x<v.x?"right":"left",v.y);
    edge.finish=port(v,u.x<v.x?"left":"right",u.y);
  }else{
    edge.start=port(u,u.y<v.y?"bottom":"top",v.x);
    edge.finish=port(v,u.y<v.y?"top":"bottom",u.x);
  }
}

function laneBend(p,y,lane){
  if(p.side==="left"||p.side==="right")return y;
  return y+(p.side==="top"?-1:1)*(11+lane%4*3);
}

function route(edge,width,gutter,lanes){
  const [x,y]=locatePort(edge.start),[tx,ty]=locatePort(edge.finish);
  const path="M"+x+" "+y;
  if(!edge.side){
    if(edge.u.row===edge.v.row)return path+" L"+tx+" "+ty;
    const h=y+(ty-y)*(x===tx ? .5 : x<tx ? .68 : .32);
    return path+" V"+h+" H"+tx+" V"+ty;
  }
  const step=Math.min(10,(gutter-16)/Math.max(1,lanes[edge.side].length-1));
  const offset=gutter-12-step*edge.lane;
  const rail=edge.side==="left"?offset:width-offset;
  const a=laneBend(edge.start,y,edge.lane),b=laneBend(edge.finish,ty,edge.lane);
  return path+(a===y?"":" V"+a)+" H"+rail+" V"+b+" H"+tx+(b===ty?"":" V"+ty);
}

function routeEdges(edges,boxes,width,gutter){
  indexRows(boxes);
  const lanes={left:[],right:[]};
  const routes=edges.map(e=>({...e,u:boxes.get(e.from),v:boxes.get(e.to)}));
  routes.sort((a,b)=>Math.min(a.u.top,a.v.top)-Math.min(b.u.top,b.v.top));
  for(const e of routes){
    const {u,v}=e;
    const neighbors=u.row===v.row && Math.max(u.left,v.left)-Math.min(u.right,v.right)<60;
    const adjacent=Math.abs(u.row-v.row)===1 && (u.group===v.group || u.header&&v.header);
    if(!neighbors&&!adjacent)assignLane(e,lanes);
    ends(e);
  }
  return routes.map(e=>({...e,d:route(e,width,gutter,lanes)}))
    .sort((a,b)=>Number(a.linked)-Number(b.linked));
}

if(typeof module!=="undefined")module.exports={visibleEdges,routeEdges};
