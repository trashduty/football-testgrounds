/* BTB's conservative, explainable single-topic taxonomy. No external model or API calls. */
(function(root){
  "use strict";
  const labels={
    consumer:"Sportsbook rules & consumer advocacy",
    education:"Betting education & statistical research",
    predictions:"Model predictions & picks",
    trends:"Historical betting trends",
    highlights:"Bad beats & game highlights",
    market:"Market analysis & line movement",
    promotion:"Promotions & announcements",
    record:"Results & track record",
    commentary:"Sports commentary",
    unclear:"Other / unclear",
    missing:"Text not available"
  };
  const order=Object.keys(labels);
  // Manually reviewed posts from the account's collected text. Overrides take precedence.
  const overrides={
    "2132867400861368551":"consumer", // linked-account privacy terms
    "2133565125541965880":"consumer", // void/resettlement rule
    "2133576311159377962":"consumer", // wagering taxes
    "2135232028543197262":"highlights", // bad beat roundup
    "2136187369636446343":"predictions", // Texans model prediction
    "2136508315358384421":"education", // buying the half point
    "2133248256004198749":"trends", // ATS playoff seeding
    "2133927765942350169":"predictions", // title odds
    "2134302674040561842":"predictions",
    "2134304987782246835":"predictions",
    "2133211797406507252":"education",
    "2132970102542807453":"promotion", // office hours announcement
    "2125322270277329404":"education",
    "2124255246239310091":"predictions",
    "2124891186670567593":"commentary",
    "2124244566949970119":"commentary",
    "2132340864391492071":"record",
    "2132341222824100212":"record",
    "2132693429302026695":"record",
    "2132204421698519548":"highlights",
    "2136566858639962196":"commentary"
  };
  const tests={
    consumer:/\b(terms (?:and|&) conditions|terms of (?:use|service)|house rules?|settle(?:ment|d)|resettl\w*|void(?:ed|ing)? bets?|rule changes?|overturn(?:ed|ing)?|forfeit(?:ed|ure)?|account limits?|account restrictions?|limiting bettors|limited by|banned by|bank(?:ed)? accounts?|financial data|privacy polic\w*|tax(?:es|ation|able)?|deduct(?:ion|ible)?|consumer protection)\b/i,
    highlights:/\b(bad beats?|backdoor covers?|back door covers?|block(?:ed)? (?:six|6|field goal)|walk[- ]off|buzzer beat(?:er|ing)|last[- ]second (?:touchdown|shot|score|play|air strike)|hail mary|game[- ]winning (?:touchdown|field goal|shot|play)|highlight(?:s| reel))\b/i,
    promotion:/\b(subscrib\w*|promo(?:tion)? code|discount code|sign up|signup|join (?:us|our|google meeting)|free trial|limited[- ]time offer|midseason sale|season (?:pass|package)|monthly (?:package|subscription)|office hours|link in bio)\b|btb10/i,
    record:/\b(season record|our record|betstamp verified|win(?:ning)? streak|perfect \d+[-–]\d+ week|went \d+[-–]\d+|finished \d+[-–]\d+|units (?:won|lost|profit)|profit(?:able)? season|results (?:are|from|for) (?:in|week|the week))\b/i,
    education:/\b(break[- ]?even|expected value|implied probability|probability of (?:winning|covering)|sample size|variance|bankroll|overround|vig(?:orish)?|buy(?:ing)? (?:a |the )?(?:half[- ]?point|hook|point)|key numbers?|closing line value|price matters|juice matters|how (?:to|does|do) (?:bet(?:ting)?|calculat\w*|price|read|interpret)|bettors (?:should|need to|must)|betting myth|betting misconception|fair (?:odds|price)|regression to the mean|correlation|backtest(?:ing)?|out[- ]of[- ]sample|simulation)\b/i,
    market:/\b(line movement|line (?:moved|moves|moving|opened|closed|shifts|shifted)|market (?:moved|moves|moving|adjustment|consensus)|steam (?:move|like)|reverse line movement|closing line|opening line|opener|market pricing|line shopping|odds moved|price moved|market price|betting splits|sharp money|public money|\+clv)\b/i,
    predictions:/\b(our model|model (?:shows|predicts|projection|projects|prediction|edge|ratings|has)|project(?:ed|ion) (?:spread|total|score|margin)|model vs market|fair line|best bet|game of the year|we(?:'re| are) betting|we(?:'re| are) backing|our (?:bet|play|pick)|betting (?:the|on) [\w ]{2,35} (?:at|[-+]\d)|edge (?:of|to be had)|cover probability|moneyline prediction|power ratings?|title odds|chance (?:of|to) win(?:ning)? (?:the )?(?:title|championship|playoff))\b/i,
    trends:/\b(historical(?:ly)?|since (?:19|20)\d{2}|against the spread record|ats (?:record|trend|results|performance)|\d+[-–]\d+ ats|cover percentage|cover rate|scoring trends?|season[- ]to[- ]date (?:split|trend)|past \d+ (?:seasons|years)|in my database|since week \d+|all[- ]time (?:record|rank)|last \d+ (?:seasons|years)|conference (?:record|ats))\b/i,
    commentary:/\b(officiating|referee(?:s)?|replays? (?:are|were)|script writers|injury (?:news|update)|transfer portal|head coach|coaching (?:change|hire)|swap jerseys|big broed|game thread)\b/i
  };
  // A post is assigned its primary editorial angle, not every matching keyword.
  function classify(post){
    const override=overrides[String(post.id)];
    if(override)return {key:override,method:"Reviewed"};
    const txt=String(post.excerpt||"").replace(/https?:\/\/\S+/gi," ").replace(/’/g,"'").trim();
    if(!txt)return {key:"missing",method:"No text"};
    if(tests.consumer.test(txt))return {key:"consumer",method:"Keyword rule"};
    if(tests.highlights.test(txt))return {key:"highlights",method:"Keyword rule"};
    if(tests.promotion.test(txt))return {key:"promotion",method:"Keyword rule"};
    if(tests.record.test(txt))return {key:"record",method:"Keyword rule"};
    // Explicit picks beat supporting trend/market/education language.
    if(tests.predictions.test(txt))return {key:"predictions",method:"Keyword rule"};
    if(tests.education.test(txt))return {key:"education",method:"Keyword rule"};
    if(tests.market.test(txt))return {key:"market",method:"Keyword rule"};
    if(tests.trends.test(txt))return {key:"trends",method:"Keyword rule"};
    if(tests.commentary.test(txt))return {key:"commentary",method:"Keyword rule"};
    return {key:"unclear",method:"No confident match"};
  }
  const api={labels,order,classify};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.BTBTopics=api;
})(typeof window!=="undefined"?window:globalThis);
