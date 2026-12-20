"use strict";
const impactLabels={unaffected:"影響なし",action:"要修正",resolved:"対応済み"};

function impactHeader(source,target,label){
  return "roadmap-impact "+source.id+" "+target.id+" "+source.version+" "+label;
}

function impactControls(box,n,source,record){
  const wrap=add(box,"details","impactEdit","");
  wrap.dataset.section="impact-"+n.id+"-"+source.id;
  add(wrap,"summary","",record?"判定を更新":"影響を記録");
  add(wrap,"p","","この変更が "+n.id+" 全体に与える影響を選んでください。");
  const buttons=add(wrap,"div","impactChoices","");
  const code=add(wrap,"code","impactText","");
  const copy=add(wrap,"button","impactCopy","記録用の行をコピー");
  code.hidden=copy.hidden=true;
  for(const label of Object.values(impactLabels)){
    const b=add(buttons,"button","",label);
    b.setAttribute("aria-pressed","false");
    b.onclick=()=>{
      for(const other of buttons.children)other.setAttribute("aria-pressed",String(other===b));
      code.textContent=impactHeader(source,n,label);
      code.hidden=copy.hidden=false;
      copy.textContent="記録用の行をコピー";
    };
  }
  copy.onclick=async()=>{
    try{
      await navigator.clipboard.writeText(code.textContent);
      copy.textContent="コピーしました";
    }catch{
      const selection=window.getSelection();
      selection.selectAllChildren(code);
      copy.textContent="選択した行を手動でコピーしてください";
    }
  };
  add(wrap,"p","minor","対象Issueのコメント先頭にこの行を貼り、2行目以降に理由や対応PRを書いて投稿します。理由はGitHubに残ります。");
  const links=add(wrap,"div","impactLinks","");
  for(const issue of n.issues)external(links,"Issue #"+issue.number+" で記録","https://github.com/"+profile.repository+"/issues/"+issue.number+"#issuecomment-new");
  const help=add(wrap,"p","minor","書き込み権限のある人の最新の記録を次の集計で反映します。すぐに反映するには ");
  external(help,"Update roadmap の Run workflow",$("syncInfo").querySelector("a").href);
}

function impactPanel(area,n){
  if(n.status!=="Done"||!n.issues.length||!profile?.repository)return;
  const sources=new Set([...n.checks.filter(x=>x.newer).map(x=>x.id),...Object.keys(n.impacts)]);
  if(!sources.size)return;
  const box=add(area,"section","impactBox","");
  add(box,"h2","","変更の影響を確認");
  for(const id of sources){
    const source=nodes.get(id),record=n.impacts[id];
    if(!source?.version)continue;
    const row=add(box,"div","impactRow","");
    const line=add(row,"div","impactLinks","");
    const button=add(line,"button","sourceLink",source.id+" "+source.name);
    button.onclick=()=>inspect(id);
    const open=!record||record.result==="action";
    add(line,"strong",open?"impactOpen":"",record?impactLabels[record.result]:"未確認");
    if(record)external(line,"記録 #"+record.issue,"https://github.com/"+profile.repository+"/issues/"+record.issue);
    if(source.status==="Done"||n.kinds[id]==="conditional")impactControls(row,n,source,record);
    else add(row,"span","minor","未完了の参照元は、完了後に確認してください。");
  }
  add(box,"p","minor","参照元が再び変わると再確認が必要です。完了条件の判定とカンバンの状態は変わりません。");
}
