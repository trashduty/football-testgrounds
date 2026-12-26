"use strict";
const $=id=>document.getElementById(id);
const METRICS=["impression_count","like_count","reply_count","retweet_count","quote_count","bookmark_count"];
const ACTIONS=METRICS.slice(1);
const LABEL={image:"Image / graphic",video:"Native video",GIF:"GIF","external link":"External link","text / other":"Text / other","unknown media":"Unknown media"};
const timeZone="America/Phoenix";
const dayFmt=new Intl.DateTimeFormat("en-CA",{timeZone,year:"numeric",month:"2-digit",day:"2-digit"});
const hourFmt=new Intl.DateTimeFormat("en-US",{timeZone,hour:"numeric",hourCycle:"h23"});
const weekFmt=new Intl.DateTimeFormat("en-US",{timeZone,weekday:"short"});
const DAY=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
const n=(v,d=0)=>Number.isFinite(v)?v.toLocaleString("en-US",{maximumFractionDigits:d,minimumFractionDigits:d}):"—";
const percent=(v,d=1)=>Number.isFinite(v)?n(v,d)+"%":"—";
const valid=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pd=s=>dayFmt.format(new Date(s));
const age=p=>(Date.parse(p.observed)-Date.parse(p.created))/3600000;
const sum=a=>a.reduce((x,y)=>x+y,0);
const avg=a=>a.length?sum(a)/a.length:null;
const med=a=>{if(!a.length)return null;const b=[...a].sort((x,y)=>x-y),m=b.length>>1;return b.length%2?b[m]:(b[m-1]+b[m])/2};
const vals=rows=>rows.map(r=>r.impression_count).filter(valid);
const interactions=r=>ACTIONS.every(k=>valid(r[k]))?sum(ACTIONS.map(k=>r[k])):null;
const rate=r=>valid(r.impression_count)&&r.impression_count>0&&valid(interactions(r))?100*interactions(r)/r.impression_count:null;
const groups=(rows,key)=>{const m=new Map();for(const r of rows){const k=key(r);if(!m.has(k))m.set(k,[]);m.get(k).push(r)}return m};
function stat(rows){
 const a=vals(rows), sorted=[...a].sort((x,y)=>y-x), matched=rows.filter(r=>valid(r.impression_count)&&valid(interactions(r)));
 const total=sum(a), denom=sum(matched.map(r=>r.impression_count));
 return {posts:rows.length,known:a.length,total,mean:avg(a),median:med(a),p90:a.length?sorted[a.length-Math.ceil(a.length*.9)]:null,
  rate:denom?1000*sum(matched.map(interactions))/denom:null,matched:matched.length,
  breakout:a.length?100*a.filter(x=>x>=1000).length/a.length:null,
  share:total?100*sum(sorted.slice(0,5))/total:null,robust:avg(sorted.slice(5))};
}
let data,posts=[],filtered=[],page=0,chartMode="rolling",points=[],anchor,loadSource="";
const pageSize=15;
function parse(data){
 if(data.schema!==1||!Array.isArray(data.columns)||!Array.isArray(data.posts))throw Error("Unrecognized dataset.");
 return data.posts.map(r=>Object.fromEntries(data.columns.map((k,i)=>[k,r[i]]))).filter(p=>p.id&&p.created).map(p=>{const t=BTBTopics.classify(p);return {...p,topic:t.key,topic_method:t.method}});
}
async function load(){
 const relative="data.json";
 // GitHub Pages branch builds may lag automated commits. Prefer the public current branch data on Pages.
 const urls=location.hostname.endsWith("github.io")?["https://raw.githubusercontent.com/trashduty/football-testgrounds/main/docs/x-analytics/data.json?t="+Math.floor(Date.now()/300000),relative]:[relative];
 let err;
 for(const url of urls){try{const res=await fetch(url,{cache:"no-store"});if(!res.ok)throw Error("HTTP "+res.status);let d=await res.json();posts=parse(d);data=d;loadSource=url===relative?"Pages copy":"current GitHub branch";return}catch(e){err=e}}
 throw err;
}
function dateRange(){
 const choice=$("period").value;
 if(choice==="all")return ["0000-01-01",pd(anchor)];
 if(choice==="custom")return [$("start").value||"0000-01-01",$("end").value||pd(anchor)];
 const a=new Date(anchor);a.setUTCDate(a.getUTCDate()-Number(choice)+1);return [pd(a),pd(anchor)];
}
function snapshot(p){
 const mode=$("snapshot").value;
 if(mode==="latest")return p;
 if(mode==="mature")return age(p)>=168?p:null;
 const snap=p.snapshots?.[mode];if(!snap)return null;
 return {...p,...Object.fromEntries(data.snapshot_columns.map((k,i)=>[k,snap[i]]))};
}
function matches(p,range,ignoreTopic=false){
 const k=$("kind").value, f=$("format").value, d=pd(p.created);
 return d>=range[0]&&d<=range[1]&&(k==="all"||(k==="roots"&&p.kind!=="reply")||p.kind===k)&&(f==="all"||p.format===f)&&(ignoreTopic||$("topic").value==="all"||p.topic===$("topic").value);
}
function select(range,ignoreTopic=false){return posts.filter(p=>matches(p,range,ignoreTopic)).map(snapshot).filter(Boolean).sort((a,b)=>a.created.localeCompare(b.created))}
function delta(current,previous){if(!valid(current)||!valid(previous)||previous===0)return "";let x=(current/previous-1)*100;return '<span class="'+(x>=0?"positive":"negative")+'">'+(x>=0?"+":"")+n(x,1)+'% vs prior period</span>'}
function renderKPIs(rows,range){
 const s=stat(rows);let prior=null;
 const t=Number($("period").value);
 if(t>0){const old=new Date(anchor),e=new Date(anchor);old.setUTCDate(old.getUTCDate()-2*t+1);e.setUTCDate(e.getUTCDate()-t);prior=stat(select([pd(old),pd(e)]))}
 const meanNote=prior?.known?delta(s.mean,prior.mean):"Cumulative public impressions / measured post";
 const medianNote=prior?.known?delta(s.median,prior.median):"Typical post, less sensitive to viral outliers";
 const cards=[["Avg. impressions / post",n(s.mean),meanNote,true],["Median impressions / post",n(s.median),medianNote,true],
 ["Total impressions",n(s.known?s.total:null),"Sum across eligible measured posts"],["Posts measured",n(s.known),n(s.posts)+" eligible · "+n(s.posts-s.known)+" missing impressions"],
 ["90th percentile",n(s.p90),"Top 10% threshold"],["Interactions / 1,000",n(s.rate,2),n(s.matched)+" posts with complete interaction counts"],
 ["Posts at 1,000+ views",percent(s.breakout),"Proportion reaching ≥ 1,000"],["Top 5 share of reach",percent(s.share),s.known>5?"Mean excluding top 5: "+n(s.robust):"Too few posts for exclusion comparison"]];
 $("kpis").innerHTML=cards.map(([label,val,note,main])=>'<article class="kpi '+(main?"main":"")+'"><div class="kpi-label">'+esc(label)+'</div><div class="kpi-value">'+esc(val)+'</div><div class="kpi-sub">'+note+'</div></article>').join("");
}
function chartPoints(rows){
 const measured=rows.filter(p=>valid(p.impression_count));
 if(chartMode==="monthly")return [...groups(measured,p=>pd(p.created).slice(0,7))].map(([x,r])=>({x,mean:avg(vals(r)),median:med(vals(r)),count:r.length}));
 return measured.map((p,i)=>{const list=measured.slice(Math.max(0,i-29),i+1);return {x:pd(p.created),mean:avg(vals(list)),median:med(vals(list)),count:list.length}});
}
function drawChart(){
 const c=$("chart");if(!c)return;const w=Math.max(280,c.clientWidth),h=300,ratio=window.devicePixelRatio||1;c.width=w*ratio;c.height=h*ratio;
 const ctx=c.getContext("2d");ctx.scale(ratio,ratio);ctx.clearRect(0,0,w,h);ctx.font="11px system-ui";ctx.fillStyle="#a3b0b8";
 if(!points.length){ctx.textAlign="center";ctx.fillText("No observations match these filters.",w/2,h/2);return}
 const m={left:63,right:16,top:17,bottom:37},cw=w-m.left-m.right,ch=h-m.top-m.bottom;
 const rawMax=Math.max(1,...points.map(p=>Math.max(p.mean,p.median)));let step=Math.pow(10,Math.floor(Math.log10(rawMax/4)));step*=Math.ceil(rawMax/4/step);const ymax=step*4;
 const xx=i=>m.left+(points.length===1?cw/2:i/(points.length-1)*cw),yy=v=>m.top+ch*(1-v/ymax);
 ctx.textAlign="right";ctx.textBaseline="middle";
 for(let i=0;i<=4;i++){const v=i*step,y=yy(v);ctx.strokeStyle="#2a3238";ctx.beginPath();ctx.moveTo(m.left,y);ctx.lineTo(w-m.right,y);ctx.stroke();ctx.fillStyle="#a3b0b8";ctx.fillText(n(v),m.left-8,y)}
 ctx.textBaseline="top";ctx.textAlign="center";
 const ticks=Math.min(w<600?4:7,points.length);for(let i=0;i<ticks;i++){let index=ticks===1?0:Math.round(i*(points.length-1)/(ticks-1));const p=points[index];let x=xx(index);ctx.fillStyle="#a3b0b8";ctx.textAlign=i===0?"left":i===ticks-1?"right":"center";ctx.fillText(p.x,x,h-m.bottom+12)}
 for(const [field,color] of [["mean","#70e394"],["median","#86b5e8"]]){ctx.strokeStyle=color;ctx.lineWidth=2.4;ctx.lineJoin="round";ctx.beginPath();points.forEach((p,i)=>{const x=xx(i),y=yy(p[field]);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.stroke();if(points.length===1){ctx.fillStyle=color;ctx.beginPath();ctx.arc(xx(0),yy(points[0][field]),4,0,2*Math.PI);ctx.fill()}}
}
function renderTrend(rows){
 points=chartPoints(rows);$("trend-note").textContent=chartMode==="rolling"?"Average and median of the trailing 30 measured posts (first 29 use available posts).":"Average and median by publication month. Partial months are included.";
 const p=points.at(-1);$("trend-summary").textContent=p?"Latest point: "+p.x+" · "+n(p.mean)+" average · "+n(p.median)+" median · "+p.count+" measured posts":"No data for this view.";drawChart();
}
function renderTopics(rows){
 const selected=$("topic").value;
 const count=rows.length, noText=rows.filter(r=>r.topic==="missing").length, unclear=rows.filter(r=>r.topic==="unclear").length, assigned=count-noText-unclear;
 const review=rows.filter(r=>r.topic_method==="Reviewed").length;
 const coverage=count?100*assigned/count:0;
 $("topic-coverage").innerHTML='<div><strong>'+n(assigned)+' / '+n(count)+'</strong> posts assigned a topic</div><div class="progress" aria-hidden="true"><i style="width:'+coverage+'%"></i></div><span>'+n(review)+' reviewed · '+n(unclear)+' unclear · '+n(noText)+' without text</span>';
 const measure=$("topic-sort").value, groupsByTopic=groups(rows,r=>r.topic);
 const topics=[...groupsByTopic].map(([k,r])=>({k,...stat(r),count:vals(r).length,top:r.filter(p=>valid(p.impression_count)).sort((a,b)=>b.impression_count-a.impression_count)[0]}));
 const known=topics.filter(s=>s.k!=="missing"&&s.k!=="unclear"),unknown=topics.filter(s=>s.k==="missing"||s.k==="unclear");
 const isSparse=s=>s.known<5;
 known.sort((a,b)=>Number(isSparse(a))-Number(isSparse(b))||(b[measure]??-1)-(a[measure]??-1)||BTBTopics.order.indexOf(a.k)-BTBTopics.order.indexOf(b.k));
 unknown.sort((a,b)=>BTBTopics.order.indexOf(a.k)-BTBTopics.order.indexOf(b.k));
 const m=Math.max(1,...known.filter(s=>!isSparse(s)).map(s=>s.median??0));
 const tableRows=[...known,...unknown];
 $("topic-table").innerHTML=tableRows.length?'<table class="topic-table"><thead><tr><th>Primary topic</th><th class="num">Posts</th><th class="num">Median</th><th class="num">Average</th><th class="num">Total</th><th class="num">Interactions / 1k</th><th class="num">≥ 1K</th><th class="num">Top post</th></tr></thead><tbody>'+tableRows.map(s=>{
  const un=s.k==="missing"||s.k==="unclear";
  return '<tr class="'+(un?"unknown":"")+'"><td><button type="button" class="topic-btn '+(selected===s.k?"active":"")+'" data-topic="'+esc(s.k)+'" aria-pressed="'+(selected===s.k)+'">'+esc(BTBTopics.labels[s.k])+'</button>'+(isSparse(s)&&!un?'<span class="topic-sample"> · Small sample</span>':'')+'</td><td class="num">'+n(s.known)+(s.posts>s.known?' / '+n(s.posts):'')+'</td><td class="num"><strong>'+n(s.median)+'</strong>'+(!un&&!isSparse(s)?'<div class="mini-bar"><i style="width:'+((s.median??0)/m*100)+'%"></i></div>':'')+'</td><td class="num">'+n(s.mean)+'</td><td class="num">'+n(s.known?s.total:null)+'</td><td class="num">'+n(s.rate,2)+'</td><td class="num">'+percent(s.breakout)+'</td><td class="num">'+(s.top?'<a href="https://x.com/'+esc(data.handle)+'/status/'+esc(s.top.id)+'" target="_blank" rel="noopener">'+n(s.top.impression_count)+' ↗</a>':'—')+'</td></tr>';
 }).join("")+'</tbody></table>':'<p class="empty">No data match these filters.</p>';
 $("topic-table").querySelectorAll("[data-topic]").forEach(b=>b.addEventListener("click",()=>{$("topic").value=selected===b.dataset.topic?"all":b.dataset.topic;render()}));
 $("topic-note").textContent=(selected==="all"?"":"Comparison shows all topics under the other filters. Click the selected topic again to clear it. ")+"Text-based categories are approximate and do not inspect photos, videos, linked articles or quoted posts. Topics with fewer than five measured posts are marked as small samples and ranked below larger samples; unclear and missing-text posts remain visible separately. Coverage can be non-random; do not treat the categorized subset as representative of the full archive.";
}
function renderFormats(rows){
 let g=[...groups(rows,r=>r.format)].map(([k,r])=>({k,...stat(r)})).sort((a,b)=>(b.median??-1)-(a.median??-1));
 const max=Math.max(1,...g.map(s=>s.median??0));
 $("formats").innerHTML=g.length?'<table><thead><tr><th>Format</th><th class="num">N</th><th class="num">Median</th><th class="num">Avg.</th><th class="num">Int. / 1k</th></tr></thead><tbody>'+g.map(s=>'<tr><td>'+esc(LABEL[s.k]||s.k)+'</td><td class="num">'+n(s.known)+'</td><td class="num"><strong>'+n(s.median)+'</strong><div class="mini-bar"><i style="width:'+((s.median??0)/max*100)+'%"></i></div></td><td class="num">'+n(s.mean)+'</td><td class="num">'+n(s.rate,1)+'</td></tr>').join("")+'</tbody></table>':'<p class="empty">No data.</p>';
}
function renderEngagement(rows){
 const labels={like_count:"Likes",reply_count:"Replies",retweet_count:"Reposts",quote_count:"Quotes",bookmark_count:"Bookmarks"};
 const rates=ACTIONS.map(k=>{const r=rows.filter(p=>valid(p[k])&&valid(p.impression_count));const denom=sum(r.map(p=>p.impression_count));return [k,denom?1000*sum(r.map(p=>p[k]))/denom:null,r.length]});
 const mx=Math.max(.001,...rates.map(r=>r[1]??0));$("engagement").innerHTML=rates.map(([k,v,count])=>'<div class="metric-row" title="'+n(count)+' matched posts"><span>'+labels[k]+'</span><div class="metric-bar"><i style="width:'+((v??0)*100/mx)+'%"></i></div><span class="metric-num">'+n(v,2)+'</span></div>').join("");
}
function renderHeat(rows){
 const measured=rows.filter(p=>valid(p.impression_count));const hour=p=>Number(hourFmt.format(new Date(p.created)));
 const g=groups(measured,p=>weekFmt.format(new Date(p.created))+"-"+Math.floor(hour(p)/4));
 let cells=[];for(const day of DAY)for(let h=0;h<6;h++){const r=g.get(day+"-"+h)||[];cells.push({day,h,count:r.length,median:med(vals(r))})}
 const supported=cells.filter(c=>c.count>=5).sort((a,b)=>b.median-a.median);const mx=Math.max(1,...supported.map(c=>c.median));
 let html='<div></div>'+["12–4a","4–8a","8a–12p","12–4p","4–8p","8p–12a"].map(x=>'<div class="heat-label">'+x+'</div>').join("");
 for(const day of DAY){html+='<div class="heat-label day">'+day+'</div>';for(const c of cells.filter(c=>c.day===day)){const sparse=c.count<5;const color='rgba(49, 157, 89,'+(0.10+0.67*(c.median??0)/mx)+')';html+='<div class="heat-cell '+(sparse?"sparse":"")+'" '+(sparse?"":'style="background:'+color+'"')+' title="'+day+' · '+c.count+' measured posts">'+(sparse?"—":n(c.median))+'<small>n='+c.count+'</small></div>'}}
 $("heatmap").innerHTML=html;const best=supported[0];$("timing-note").textContent=(best?"Highest observed median: "+best.day+" "+["12–4 AM","4–8 AM","8 AM–noon","noon–4 PM","4–8 PM","8 PM–midnight"][best.h]+" · "+n(best.median)+" impressions (n="+best.count+"). ":"")+"Cells with fewer than five measured posts are suppressed; timing is not a causal finding.";
}
function renderMonths(rows){
 const months=[...groups(rows,p=>pd(p.created).slice(0,7))].reverse();
 $("months").innerHTML=months.length?'<table><thead><tr><th>Month</th><th class="num">Measured</th><th class="num">Total</th><th class="num">Average</th><th class="num">Median</th><th class="num">≥ 1K</th><th class="num">Int. / 1K</th></tr></thead><tbody>'+months.map(([k,r])=>{const s=stat(r);return '<tr><td>'+k+'</td><td class="num">'+n(s.known)+'</td><td class="num">'+n(s.known?s.total:null)+'</td><td class="num">'+n(s.mean)+'</td><td class="num"><strong>'+n(s.median)+'</strong></td><td class="num">'+percent(s.breakout)+'</td><td class="num">'+n(s.rate,2)+'</td></tr>'}).join("")+'</tbody></table>':'<p class="empty">No data.</p>';
}
function rankValue(p,k){if(k==="rate")return p.impression_count>=100?rate(p):null;if(k==="shares")return valid(p.retweet_count)&&valid(p.quote_count)?p.retweet_count+p.quote_count:null;if(k==="created")return Date.parse(p.created);return p[k]}
function renderLeaderboard(){
 const q=$("search").value.toLowerCase().trim(),k=$("rank").value;
 const rows=filtered.filter(p=>!q||(p.id+" "+p.excerpt+" "+p.kind+" "+p.format+" "+BTBTopics.labels[p.topic]).toLowerCase().includes(q)).filter(p=>valid(rankValue(p,k))).sort((a,b)=>rankValue(b,k)-rankValue(a,k)||b.created.localeCompare(a.created));
 const pages=Math.max(1,Math.ceil(rows.length/pageSize));page=Math.min(page,pages-1);
 const part=rows.slice(page*pageSize,(page+1)*pageSize);
 $("leaderboard").innerHTML=part.length?'<table><thead><tr><th>Rank</th><th>Post</th><th>Type / format / topic</th><th class="num">Impressions</th><th class="num">Likes</th><th class="num">Replies</th><th class="num">Reposts</th><th class="num">Quotes</th><th class="num">Bookmarks</th><th class="num">Int. rate</th><th>Observed at</th></tr></thead><tbody>'+part.map((p,i)=>'<tr><td>'+n(page*pageSize+i+1)+'</td><td class="post-desc"><a href="https://x.com/'+esc(data.handle)+'/status/'+esc(p.id)+'" target="_blank" rel="noopener">'+esc(p.excerpt||"View post on X ↗")+'</a><small>'+esc(pd(p.created))+' · '+esc(p.id)+'</small></td><td><span class="pill">'+esc(p.kind)+'</span><br>'+esc(LABEL[p.format]||p.format)+'<span class="topic-tag">'+esc(BTBTopics.labels[p.topic])+'</span></td><td class="num"><strong>'+n(p.impression_count)+'</strong></td><td class="num">'+n(p.like_count)+'</td><td class="num">'+n(p.reply_count)+'</td><td class="num">'+n(p.retweet_count)+'</td><td class="num">'+n(p.quote_count)+'</td><td class="num">'+n(p.bookmark_count)+'</td><td class="num">'+percent(rate(p),2)+'</td><td>'+esc(pd(p.observed))+'<br><small>'+n(age(p)/24,1)+'d old</small></td></tr>').join("")+'</tbody></table>':'<p class="empty">No posts match the selected ranking and search.</p>';
 $("page-label").textContent=rows.length?(page*pageSize+1)+"–"+Math.min((page+1)*pageSize,rows.length)+" of "+n(rows.length)+" posts":"0 posts";
 $("prev").disabled=page===0;$("next").disabled=page>=pages-1;
}
function render(){
 const range=dateRange();filtered=select(range);page=0;
 $("dates").hidden=$("period").value!=="custom";
 const label=$("period").value==="all"?"All captured history":range.join(" to ");
 $("selection").textContent=label+" · "+n(filtered.length)+" eligible posts · Arizona time";
 const mode=$("snapshot").value;$("snapshot-note").textContent=mode==="latest"?"Latest recorded metrics; older posts can have longer exposure.":mode==="mature"?"Only posts measured at age ≥ 7 days.":$("snapshot").selectedOptions[0].text+" after publication; missing observations excluded.";
 renderKPIs(filtered,range);renderTrend(filtered);renderTopics(select(range,true));renderFormats(filtered);renderEngagement(filtered);renderHeat(filtered);renderLeaderboard();renderMonths(filtered);
}
function setup(){
 anchor=new Date(data.last_run.at);$("start").value=pd(new Date(data.seed.start));$("end").value=pd(anchor);
 [...new Set(posts.map(p=>p.format))].sort().forEach(f=>{$("format").add(new Option(LABEL[f]||f,f))});
 BTBTopics.order.forEach(k=>$("topic").add(new Option(BTBTopics.labels[k],k)));
 const run=data.last_run,ageDays=(Date.now()-Date.parse(run.at))/86400000,partial=run.status.includes("Partial")||run.status.includes("incomplete")||run.status.includes("cap")||run.status.includes("warnings");
 $("status").className="status "+(partial||ageDays>2?"warn":"");
 $("status").innerHTML='<span class="status-dot"></span><span>'+esc(run.status)+' · '+esc(new Date(run.at).toLocaleString("en-US",{timeZone,dateStyle:"medium",timeStyle:"short"}))+' AZ</span>';
 $("baseline").textContent=n(data.seed.posts)+" authored posts imported from "+pd(data.seed.start)+" to "+pd(data.seed.end)+". Baseline originals + quotes: "+n(data.seed.original_quote.mean_impressions)+" average, "+n(data.seed.original_quote.median_impressions)+" median.";
 $("coverage").textContent="Discovery queried through "+new Date(data.coverage_through).toLocaleString("en-US",{timeZone,dateStyle:"medium",timeStyle:"short"})+" AZ. Latest run: "+n(run.new)+" new, "+n(run.refreshed)+" refreshed, "+n(run.read_count)+" API post reads."+(valid(run.topic_backfill_reads)?" Historical topic backfill: "+n(run.topic_backfilled)+" text snippets from "+n(run.topic_backfill_reads)+" reads.":"")+" Source: "+loadSource+".";
 $("warnings").textContent=run.warnings?.length?"Latest API warnings: "+run.warnings.join("; "):"No warnings recorded in the latest update.";
 if(partial||ageDays>2||loadSource==="Pages copy"&&location.hostname.endsWith("github.io")){$("error").hidden=false;$("error").textContent=partial?"The latest run was partial or returned warnings. Check the coverage date; previously collected data is retained.":ageDays>2?"This dataset has not been refreshed in more than two days. Check the GitHub Actions workflow.":"Showing the Pages copy because the latest branch data could not be loaded."}
 ["period","kind","format","topic","snapshot","start","end"].forEach(id=>$(id).addEventListener("change",render));
 $("topic-sort").onchange=()=>renderTopics(select(dateRange(),true));
 $("rolling").onclick=()=>{chartMode="rolling";$("rolling").classList.add("active");$("monthly").classList.remove("active");renderTrend(filtered)};
 $("monthly").onclick=()=>{chartMode="monthly";$("monthly").classList.add("active");$("rolling").classList.remove("active");renderTrend(filtered)};
 $("rank").onchange=$("search").oninput=()=>{page=0;renderLeaderboard()};
 $("prev").onclick=()=>{page--;renderLeaderboard()};$("next").onclick=()=>{page++;renderLeaderboard()};
 $("reset").onclick=()=>{$("period").value="90";$("kind").value="roots";$("format").value="all";$("topic").value="all";$("topic-sort").value="median";$("snapshot").value="latest";$("search").value="";$("rank").value="impression_count";render()};
 $("download").onclick=()=>{
 const keys=["id","created","kind","format","observed",...METRICS,"video_view_count","excerpt","topic","topic_method"];
 const cell=v=>'"'+String(v??"").replace(/"/g,'""').replace(/^(?=[=+@-])/,"'")+'"';
 const csv=[keys.join(","),...filtered.map(p=>keys.map(k=>cell(p[k])).join(","))].join("\r\n");
 const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="btb-x-analytics.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
 new ResizeObserver(drawChart).observe($("chart"));render();
}
load().then(setup).catch(e=>{$("status").className="status error";$("status").textContent="Unable to load data";$("error").hidden=false;$("error").textContent="Dashboard data could not be loaded: "+e.message+". Please retry after the workflow publishes its report."});
