"use strict";
const assert=require("node:assert/strict");
const T=require("../docs/x-analytics/topics.js");
const cases=[
 ["FanDuel updated its terms and conditions covering bank accounts","consumer"],
 ["The book's house rules could void bets","consumer"],
 ["Buying the hook raises your break-even rate","education"],
 ["Our model shows a 6% edge on Texans -6.5 since 2017","predictions"],
 ["Week 15 bad beat / backdoor cover","highlights"],
 ["Road favorites are 6-2 ATS since 2017","trends"],
 ["The line moved from -3 to -4","market"],
 ["Subscribe today using promo code BTB10","promotion"],
 ["Perfect 4-0 week for us; season record 31-21","record"],
 ["NFL officiating needs to be standardized","commentary"],
 ["Wow!","unclear"],
 ["https://t.co/example","missing"],
 ["","missing"]
];
for(const [excerpt,expected] of cases)assert.equal(T.classify({id:"test",excerpt}).key,expected,excerpt);
assert.equal(T.classify({id:"2136187369636446343",excerpt:""}).key,"predictions");
assert.equal(T.classify({id:"2136187369636446343",excerpt:""}).method,"Reviewed");
console.log(cases.length+2,"topic classifier assertions passed");
