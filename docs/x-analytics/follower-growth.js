/* Standalone follower count chart; never uses sampled follower geography as total. */
(function(root){
"use strict";
const n=v=>Number.isFinite(v)?v.toLocaleString("en-US"):"—";
const signed=v=>Number.isFinite(v)?(v>0?"+":"")+n(v):"—";
const dateMs=d=>Date.parse(d+"T00:00:00Z");
const dateKey=t=>new Date(t).toISOString().slice(0,10);
const DAY=86400000;
const dateLabel=d=>new Date(dateMs(d)).toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"});
function normalize(data){
 if(data?.schema!==1||data.handle!=="btbanalytics1"||!Array.isArray(data.history))throw Error("Invalid follower history");
 const m=new Map();
 for(const p of data.history){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(p.date)||!Number.isFinite(dateMs(p.date))||!Number.isInteger(p.followers)||p.followers<0||!Number.isFinite(Date.parse(p.at)))continue;
  if(!m.has(p.date))m.set(p.date,p);
 }
 return [...m.values()].sort((a,b)=>a.date.localeCompare(b.date));
}
function summarize(rows){
 if(!rows.length)return null;
 const first=rows[0],last=rows.at(-1),map=new Map(rows.map(p=>[p.date,p.followers]));
 const change=days=>{const previous=map.get(dateKey(dateMs(last.date)-days*DAY));return previous===undefined?null:last.followers-previous};
 return {first,last,day:change(1),week:change(7),month:change(30),net:last===first?null:last.followers-first.followers};
}
function windowed(rows,range){
 if(!rows.length||range==="all")return rows;
 const end=dateMs(rows.at(-1).date),start=end-(Number(range)-1)*DAY;
 return rows.filter(p=>dateMs(p.date)>=start);
}
function segments(rows){
 const lines=[];
 for(const p of rows){
  const previous=lines.at(-1)?.at(-1);
  if(!previous||dateMs(p.date)-dateMs(previous.date)!==DAY)lines.push([p]);
  else lines.at(-1).push(p);
 }
 return lines;
}
function draw(rows){
 if(!rows.length)return '<div class="empty">No measured snapshots yet.</div>';
 const W=800,H=270,L=72,R=26,T=18,B=42;
 const min=Math.min(...rows.map(p=>p.followers)),max=Math.max(...rows.map(p=>p.followers));
 const step=Math.max(1,Math.ceil((max-min+2)/4)),lo=Math.max(0,Math.floor((min-1)/step)*step);
 const hi=Math.max(lo+4*step,Math.ceil((max+1)/step)*step);
 const start=dateMs(rows[0].date),end=dateMs(rows.at(-1).date);
 const x=p=>start===end?(L+W-R)/2:L+(dateMs(p.date)-start)/(end-start)*(W-L-R);
 const y=v=>T+(hi-v)/(hi-lo)*(H-T-B);
 const ticks=[];for(let v=lo;v<=hi;v+=step)ticks.push(v);
 const tickDates=[...new Set([rows[0].date,...(rows.length>2?[rows[Math.floor((rows.length-1)/2)].date]:[]),rows.at(-1).date])];
 const grid=ticks.map(v=>'<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#34414b"/><text x="'+(L-10)+'" y="'+(y(v)+4)+'" text-anchor="end" fill="#a3b0b8" font-size="12">'+n(v)+'</text>').join("");
 const line=segments(rows).filter(s=>s.length>1).map(s=>'<polyline points="'+s.map(p=>x(p)+','+y(p.followers)).join(" ")+'" fill="none" stroke="#70e394" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>').join("");
 const points=rows.map(p=>'<circle cx="'+x(p)+'" cy="'+y(p.followers)+'" r="'+(rows.length>90?2:4)+'" fill="#70e394"><title>'+p.date+': '+n(p.followers)+' followers</title></circle>').join("");
 const dates=tickDates.map(d=>'<text x="'+x({date:d})+'" y="'+(H-15)+'" text-anchor="middle" fill="#a3b0b8" font-size="12">'+dateLabel(d)+'</text>').join("");
 return '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Measured follower count from '+rows[0].date+' to '+rows.at(-1).date+'" style="display:block;width:100%;height:auto;min-width:420px">'+grid+line+points+dates+'</svg>';
}
function render(rows){
 const $=id=>document.getElementById(id);
 const status=$("follower-status"),summary=summarize(rows);
 if(!summary){status.textContent="Awaiting first measured count.";return}
 const {first,last,day,week,month,net}=summary;
 const kpi=(label,value,note)=>'<article class="kpi"><div class="kpi-label">'+label+'</div><div class="kpi-value">'+value+'</div><div class="kpi-sub">'+note+'</div></article>';
 $("follower-kpis").innerHTML=[
 kpi("Total followers",n(last.followers),"Last measured "+last.date),
 kpi("Net daily change",signed(day),"vs previous calendar day"),
 kpi("Net 7-day change",signed(week),"vs exactly 7 calendar days earlier"),
 kpi("Net 30-day change",signed(month),"vs exactly 30 calendar days earlier")
 ].join("");
 status.textContent="Tracking since "+first.date+" · "+rows.length+" measured day"+(rows.length===1?"":"s")+" · "+(net===null?"Baseline recorded":signed(net)+" net since baseline");
 function range(){
  const shown=windowed(rows,$("follower-range").value);
  $("follower-chart").innerHTML=draw(shown);
  $("follower-note").textContent=shown.length===1?"Only one measured snapshot yet. The chart will grow as daily counts are collected.":"Missing days are not interpolated. Each dot is an actual X snapshot.";
  $("follower-table").innerHTML='<table><thead><tr><th>Arizona date</th><th class="num">Followers</th><th class="num">Daily net change</th></tr></thead><tbody>'+[...shown].reverse().slice(0,30).map(p=>{
   const previous=rows.find(q=>dateMs(q.date)===dateMs(p.date)-DAY);
   return '<tr><td>'+p.date+'</td><td class="num">'+n(p.followers)+'</td><td class="num">'+signed(previous?p.followers-previous.followers:null)+'</td></tr>';
  }).join("")+'</tbody></table>';
 }
 $("follower-range").addEventListener("change",range);
 range();
 $("follower-download").addEventListener("click",()=>{
  const csv=["date_arizona,observed_at_utc,followers,source",...rows.map(p=>[p.date,p.at,p.followers,p.source==="daily account lookup"?"daily account lookup":"geography account lookup"].join(","))].join("\n");
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"})),a=document.createElement("a");
  a.href=url;a.download="btb-x-follower-history.csv";a.click();URL.revokeObjectURL(url);
 });
}
async function init(){
 const urls=location.hostname.endsWith("github.io")?["https://raw.githubusercontent.com/trashduty/football-testgrounds/main/docs/x-analytics/follower-history.json?t="+Math.floor(Date.now()/300000),"follower-history.json"]:["follower-history.json"];
 for(const url of urls){
  try{const r=await fetch(url,{cache:"no-store"});if(!r.ok)continue;render(normalize(await r.json()));return}catch(_){}
 }
 document.getElementById("follower-status").textContent="Follower history could not be loaded.";
}
if(typeof module!=="undefined"&&module.exports)module.exports={normalize,summarize,windowed,segments,draw};
else document.addEventListener("DOMContentLoaded",init);
})(typeof window!=="undefined"?window:globalThis);
