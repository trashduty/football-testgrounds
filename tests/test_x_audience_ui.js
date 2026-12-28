"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const elements={};
const doc={addEventListener(){},getElementById(id){return elements[id] ||= {value:"",innerHTML:"",textContent:"",lastElementChild:{}}}};
const context=vm.createContext({document:doc,Intl,Date,console});
vm.runInContext(fs.readFileSync("docs/x-analytics/audience.js","utf8"),context);
vm.runInContext(`geo={timezones:{Eastern:70,Pacific:30}}; $("season").value="standard"; planner();`,context);
assert.match(elements.planner.innerHTML,/Morning overlap/);
assert.match(elements.planner.innerHTML,/70%/);
assert.equal((elements.planner.innerHTML.match(/<th /g)||[]).length,8);
vm.runInContext(`
postData={snapshot_columns:["observed","impression_count"]};
posts=Array.from({length:5},(_,i)=>({kind:"original",created:new Date(Date.UTC(new Date().getUTCFullYear()-1,11,1,13,i)).toISOString(),snapshots:{"24h":[new Date().toISOString(),100+i]}}));
$("days").value="all";$("topic").value="all";$("format").value="all";$("snapshot").value="24h";$("period").value="all";timing();`,context);
assert.match(elements["timing-insight"].innerHTML,/6 AM Arizona/);
assert.match(elements["timing-note"].textContent,/5 measured of 5 eligible/);
console.log("Audience timing and overlap tests passed.");
