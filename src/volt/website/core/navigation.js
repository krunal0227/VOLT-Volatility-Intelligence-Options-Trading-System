function render(){
  chartCleanup.forEach(fn=>fn());chartCleanup=[];
  page=location.hash.slice(1);
  if(!Object.hasOwn(sections,page))page="about";
  if($("detail").open)$("detail").close();
  $("title").textContent=page==="about" ? projectName : sections[page];
  document.body.classList.toggle("intro",page==="about");
  document.title=page==="about" ? projectName : sections[page]+" · "+projectName;
  for(const b of $("nav").querySelectorAll("button")){
    b.classList.toggle("active",b.dataset.page===page);
    if(b.dataset.page===page)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  }
  const m=market(),first=m.ledger[0].date,last=m.ledger.at(-1).date;
  const captions={
    about:sections.about,
    data:"Sources, coverage and field definitions",
    overview:symbol+" straddles · "+date(first)+" – "+date(last),
    trades:symbol+" · "+m.trades.length+" closed trades · "+date(first)+" – "+date(last),
    performance:symbol+" · "+date(first)+" – "+date(last),
    volatility:"Forecasts, option surfaces and model comparisons",
    risk:"SPX · One-day loss estimates at entry",
    pricing:"European valuation and independent model checks",
    monitor:"Historical SPX quotes, rates and volatility",
    experiments:hosted?"Order decisions, portfolio replay and execution costs":"Research history, approvals and execution costs",
    files:hosted?"Download research summaries and trade records":"Intermediate tables, trade records and verification",
    methods:"Research design and simulation assumptions"
  };
  $("subtitle").textContent=captions[page];
  $("instrument").hidden=!["overview","trades","performance","volatility"].includes(page);
  $("export").hidden=["about","methods","data"].includes(page)||(page==="pricing"&&!db.reference.length);
  exportPath={overview:ledgerPath(),trades:tradePath(),performance:symbol==="SPX"?"05_spx/comparison.csv":"08_etf/comparison.csv",volatility:symbol==="SPX"?"03_forecasts/daily_variance.csv":"08_etf/"+symbol+"/daily_signals.csv",risk:"06_risk/entry_risk.csv",files:"10_verification/manifest.csv"}[page];
  $("export").innerHTML=icon("download")+(page==="files"?"Export inventory":"Export CSV");
  if(hosted){
    if(page==="files")exportPath="inventory.csv";
    if(page==="volatility")exportPath=ledgerPath();
    if(page==="experiments")exportPath="06_risk/order_decisions.csv";
  }
  if(page==="pricing")exportPath="02_models/quantlib_comparison.csv";
  if(page==="monitor")exportPath="03_forecasts/iv_history.csv";
  if(!hosted&&page==="experiments")exportPath="10_verification/experiments.csv";
  ({about,overview,data:sourceCatalog,trades,performance,volatility,risk,files,methods,monitor,pricing,experiments})[page]();
}
render();
