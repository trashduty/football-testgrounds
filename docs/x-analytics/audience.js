"use strict";
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num=v=>Number.isFinite(v)?v.toLocaleString("en-US",{maximumFractionDigits:1}):"—";
const pct=(v,d)=>d>0?num(100*v/d)+"%":"—";
const sum=a=>a.reduce((s,x)=>s+x,0);
const total=o=>sum(Object.values(o||{}));
const valid=v=>Number.isFinite(v)&&v>=0;
const median=a=>{if(!a.length)return null;const b=[...a].sort((x,y)=>x-y),m=b.length>>1;return b.length%2?b[m]:(b[m-1]+b[m])/2};
const ZONES=["Eastern","Central","Mountain","Arizona","Pacific","Alaska","Hawaii","Unknown U.S. zone"];
const HOUR=new Intl.DateTimeFormat("en-US",{timeZone:"America/Phoenix",hour:"numeric",hourCycle:"h23"});
const DAY=new Intl.DateTimeFormat("en-US",{timeZone:"America/Phoenix",weekday:"short"});
const DATE=new Intl.DateTimeFormat("en-CA",{timeZone:"America/Phoenix",year:"numeric",month:"2-digit",day:"2-digit"});
const fmtHour=h=>{h=(h+24)%24;return (h%12||12)+(h<12?" AM":" PM")};
const empty=msg=>'<div class="empty">'+esc(msg)+'</div>';
function table(headers,rows,cl=""){
 return '<table class="'+cl+'"><thead><tr>'+headers.map((h,i)=>'<th class="'+(i?"num":"")+'">'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr'+(r.best?' class="aud-best"':'')+'>'+r.cells.map((c,i)=>'<td class="'+(i?"num":"")+'">'+c+'</td>').join("")+'</tr>').join("")+'</tbody></table>';
}
let geo=null,posts=null,postData=null;
async function getJSON(name){
 const urls=location.hostname.endsWith("github.io")?["https://raw.githubusercontent.com/trashduty/football-testgrounds/main/docs/x-analytics/"+name+"?t="+Math.floor(Date.now()/300000),name]:[name];
 for(const url of urls){try{const r=await fetch(url,{cache:"no-store"});if(r.ok)return await r.json()}catch(_){}}
 throw Error("Data not available");
}
function kpi(label,v,note){return '<article class="kpi"><div class="kpi-label">'+esc(label)+'</div><div class="kpi-value">'+esc(v)+'</div><div class="kpi-sub">'+esc(note)+'</div></article>'}
function breakdown(items,denom,knownDenom,limit=10){
 if(!items.length)return empty("No identifiable locations yet.");
 return table(knownDenom===null?["Location","Followers","% of base"]:["Location","Followers","% U.S.","% known zone"],items.slice(0,limit).map(([k,v])=>({cells:[esc(k)+'<div class="aud-rank"><span style="width:'+Math.min(100,(denom?v/denom:0)*100)+'%"></span></div>',num(v),pct(v,denom),...(knownDenom===null?[]:[k==="Unknown U.S. zone"?"—":pct(v,knownDenom)])]})),"aud-zone-table");
}
function renderGeo(history){
 geo=history.at(-1);
 const status=$("geo-status");status.className="status"+(geo.complete?"":" warn");
 status.lastElementChild.textContent="Last scanned "+DATE.format(new Date(geo.at))+(geo.complete?" · complete pagination":" · capped scan");
 const us=geo.countries["United States"]||0,known=us-(geo.timezones["Unknown U.S. zone"]||0),classified=geo.scanned-(geo.unknown_country||0);
 $("geo-kpis").innerHTML=[
 kpi("Followers scanned",num(geo.scanned),num(geo.reported_followers)+" reported by X"),
 kpi("Country identified",pct(classified,geo.scanned),num(classified)+" profiles · "+num(geo.unknown_country)+" unknown"),
 kpi("U.S. followers",num(us),pct(us,geo.scanned)+" of all scanned"),
 kpi("U.S. time zone identified",pct(known,us),num(known)+" of "+num(us)+" U.S. followers")].join("");
 if(!geo.complete){$("geo-notice").hidden=false;$("geo-notice").textContent="Read cap reached. The returned follower subset may not be representative of the full account."}
 $("zones").innerHTML=breakdown(ZONES.map(z=>[z,geo.timezones[z]||0]),us,known,8);
 $("countries").innerHTML=table(["Country","Followers","% of scanned"],Object.entries(geo.countries).sort((a,b)=>b[1]-a[1]).map(([k,v])=>({cells:[esc(k),num(v),pct(v,geo.scanned)]})));
 $("states").innerHTML=breakdown(Object.entries(geo.states).filter(([k])=>!k.startsWith("Unknown")).sort((a,b)=>b[1]-a[1]),us,null);
 $("metros").innerHTML=breakdown(Object.entries(geo.metros).sort((a,b)=>b[1]-a[1]),us,null);
 $("history").innerHTML=table(["Month","Scanned","Known country","Eastern","Central","Pacific","Coverage"],[...history].reverse().map(s=>({cells:[esc(s.at.slice(0,7)),num(s.scanned),pct(s.scanned-s.unknown_country,s.scanned),num(s.timezones.Eastern||0),num(s.timezones.Central||0),num(s.timezones.Pacific||0),s.complete?"Complete":"Capped"]})));
}
function planner(){
 const daylight=$("season").value==="daylight";
 const offsets=daylight?{Eastern:3,Central:2,Mountain:1,Arizona:0,Pacific:0,Alaska:-1,Hawaii:-3}:{Eastern:2,Central:1,Mountain:0,Arizona:0,Pacific:-1,Alaska:-2,Hawaii:-3};
 const known=geo?sum(Object.entries(geo.timezones).filter(([k])=>k in offsets).map(([k,v])=>v)):0;
 const rows=[];
 for(let h=4;h<=10;h++){
   const times=Object.entries(offsets).map(([zone,offset])=>({zone,hour:(h+offset+24)%24}));
   const overlap=known?sum(times.filter(t=>t.hour>=7&&t.hour<=9).map(t=>geo.timezones[t.zone]||0)):null;
   rows.push({cells:[esc(fmtHour(h)),...times.filter(t=>t.zone!=="Arizona").map(t=>t.hour>=7&&t.hour<=9?'<span class="morning-cell">'+fmtHour(t.hour)+'</span>':fmtHour(t.hour)),overlap===null?"—":pct(overlap,known)],overlap});
 }
 const best=Math.max(...rows.map(r=>r.overlap??-1));
 rows.forEach(r=>r.best=best>=0&&r.overlap===best);
 $("planner").innerHTML=table(["Arizona","Eastern","Central","Mountain","Pacific","Alaska","Hawaii","Morning overlap"],rows,"aud-compact");
}
function timing(){
 if(!posts)return;
 const days=$("days").value,topic=$("topic").value,format=$("format").value,window=$("snapshot").value;
 const now=Date.now(), period=$("period").value,begin=period==="all"?0:now-Number(period)*86400000;
 const buckets=Array.from({length:24},()=>[]);
 let eligible=0,measured=0;
 for(const p of posts){
  if(!["original","quote"].includes(p.kind)||Date.parse(p.created)<begin||Date.parse(p.created)>now)continue;
  const weekend=["Sat","Sun"].includes(DAY.format(new Date(p.created)));
  if((days==="weekday"&&weekend)||(days==="weekend"&&!weekend))continue;
  if(topic!=="all"&&p.topic!==topic||format!=="all"&&p.format!==format)continue;
  eligible++;
  let v=p;
  if(window==="mature"&&(Date.parse(p.observed)-Date.parse(p.created))/3600000<168)continue;
  if(window!=="latest"&&window!=="mature"){
   const s=p.snapshots?.[window];if(!s)continue;
   v={...p,...Object.fromEntries(postData.snapshot_columns.map((k,i)=>[k,s[i]]))};
  }
  if(!valid(v.impression_count))continue;
  measured++;
  const actions=["like_count","reply_count","retweet_count","quote_count","bookmark_count"];
  const complete=actions.every(k=>valid(v[k]));
  buckets[Number(HOUR.format(new Date(p.created)))].push({imp:v.impression_count,actions:complete?sum(actions.map(k=>v[k])):null});
 }
 const stats=buckets.map((b,h)=>{const impressions=b.map(x=>x.imp),complete=b.filter(x=>x.actions!==null),denom=sum(complete.map(x=>x.imp));return {h,n:b.length,median:median(impressions),avg:b.length?sum(impressions)/b.length:null,rate:denom?1000*sum(complete.map(x=>x.actions))/denom:null}});
 const ranked=stats.filter(s=>s.h>=4&&s.h<=10&&s.n>=5).sort((a,b)=>b.median-a.median||b.n-a.n),best=ranked[0];
 $("timing-insight").innerHTML=best?'<strong>Strongest observed morning hour: '+fmtHour(best.h)+' Arizona time</strong> · Median '+num(best.median)+' impressions from '+num(best.n)+' posts. Test this window; this is not a causal prediction.':'<strong>Not enough comparable morning posts yet.</strong> At least five measured posts per hour are required for a timing recommendation. Expand the date range or select latest metrics as a less comparable alternative.';
 $("timing").innerHTML=table(["Arizona hour","Posts","Median impressions","Avg impressions","Interactions / 1,000"],stats.map(s=>({best:best?.h===s.h,cells:[fmtHour(s.h)+(s.n>0&&s.n<5?' <span class="aud-muted">(small sample)</span>':''),num(s.n),num(s.median),num(s.avg),num(s.rate)]})));
 $("timing-note").textContent=num(measured)+" measured of "+num(eligible)+" eligible original/quote posts. "+(["latest","mature"].includes(window)?"Latest readings at varying ages are not directly comparable.":"Actual observation window, not an exact anniversary. Missing snapshots are excluded.")+" Posting time is observational; topic, event schedules, and follower growth can confound results. No first-hour or exact 24-hour measures are available.";
}
function fillOptions(id,values){for(const [value,label] of values){const el=document.createElement("option");el.value=value;el.textContent=label;$(id).append(el)}}
async function init(){
 // Choose the current Eastern clock offset, not a fixed month assumption.
 const etHour=Number(new Intl.DateTimeFormat("en-US",{timeZone:"America/New_York",hour:"numeric",hourCycle:"h23"}).format(new Date()));
 const azHour=Number(HOUR.format(new Date()));
 $("season").value=((etHour-azHour+24)%24===3)?"daylight":"standard";
 $("season").addEventListener("change",planner);
 planner();
 for(const id of ["period","days","topic","format","snapshot"])$(id).addEventListener("change",timing);
 const g=getJSON("audience.json").then(d=>{if(d.schema!==1||!Array.isArray(d.history)||!d.history.length)throw Error();renderGeo(d.history);planner()}).catch(()=>{
  $("geo-status").className="status warn";$("geo-status").lastElementChild.textContent="Awaiting first follower scan";
  $("geo-notice").hidden=false;$("geo-notice").textContent="No measured follower geography is published yet. Run the audience refresh workflow to populate this report.";
  for(const id of ["zones","countries","states","metros","history"])$(id).innerHTML=empty("Awaiting follower scan.");
 });
 const p=getJSON("data.json").then(d=>{
   if(d.schema!==1||!Array.isArray(d.columns)||!Array.isArray(d.posts))throw Error();
   postData=d;posts=d.posts.map(r=>Object.fromEntries(d.columns.map((k,i)=>[k,r[i]]))).filter(p=>p.created&&Number.isFinite(Date.parse(p.created))).map(p=>({...p,topic:BTBTopics.classify(p).key}));
   const topicKeys=[...new Set(posts.map(p=>p.topic))].sort();
   fillOptions("topic",topicKeys.map(t=>[t,(BTBTopics.labels?.[t]||t)]));
   fillOptions("format",[...new Set(posts.map(p=>p.format).filter(Boolean))].sort().map(f=>[f,f]));
   timing();
 }).catch(()=>{$("timing-insight").textContent="Post metrics are not available.";});
 await Promise.all([g,p]);
}
if(typeof document!=="undefined")document.addEventListener("DOMContentLoaded",init);
