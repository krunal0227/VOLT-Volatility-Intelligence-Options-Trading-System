function volatility(){
  const scores=data=>table(["Model","Regime","QLIKE","Absolute error"],data.filter(x=>x.period==="holdout").map(r=>[labels[r.model],r.regime==="low"?"Low VIX":"High VIX",num(r.qlike,4),num(r.error,5)]));
  const days=[...new Set(db.surfaces.map(r=>r[0]))];
  $("content").innerHTML=card(symbol+" · Implied and forecast volatility",plot("vol",["Implied","Forecast"]))+
    '<section class="card"><div class="row"><h2>SPX volatility smile</h2><div class="actions">'+dropdown("sampleDay","Calibration date",days.map(d=>[d,date(d)]),days.at(-1))+
    dropdown("expiry","Days to expiry",[],"")+'</div></div><div id="smileArea"></div></section>'+
    '<div class="grid equal">'+card("SPX · 2021–2023",scores(db.forecast))+card("VIX · 2024–2025",scores(db.vix))+'</div>'+
    card("Forecast horizon · 2015–2020",'<p class="note">Both horizons are scored against the same five sessions following entry. Lower error is better.</p>'+table(["Model","Horizon","Sessions","QLIKE","Absolute error"],db.horizon.map(r=>[labels[r.model],r.horizon,r.observations,num(r.qlike,4),num(r.absolute_error,5)])))+
    card("Cross-market volatility",'<p class="note">2021–2023 · Five-session changes in log volatility ratios versus VIX after a two-standard-deviation signal. Positive changes indicate mean reversion in the direction tested.</p>'+
    table(["Index","Signal","Observations","Mean reversion","Reverted"],db.cross.filter(x=>x.start===2021).map(r=>[r.asset,r.signal,r.observations,pct(r.mean_reversion),pct(r.fraction_reverting,0)])))+
    card("Implied correlation and dispersion",'<p class="note">Annual averages of Cboe indices. The final column compares daily changes in COR1M and DSPX. These are index observations.</p>'+
    table(["Year","Sessions","COR1M","COR3M","DSPX","Change correlation"],db.dispersion.map(r=>[r.year,r.sessions,num(r.correlation_1m),num(r.correlation_3m),num(r.dispersion),num(r.change_correlation,3)])))+
    card("Numerical convergence",'<p class="note">Synthetic option values compared with the analytical or numerical reference.</p>'+table(["Model","Side","Resolution","Price","Reference","Error"],db.convergence.map(r=>[r.model,r.side===1?"Call":"Put",r.resolution==null?"—":num(r.resolution,r.resolution<1?3:0),num(r.price,5),num(r.reference,5),num(r.error,5)])));
  chart("vol",market().ledger,["implied","forecast"],n=>pct(n,1),{labels:["Implied","Forecast"]});
  function showSmile(){
    if($("smile"))chartCleanup.pop()();
    const slice=db.surfaces.filter(r=>r[0]===$("sampleDay").value&&r[1]===Number($("expiry").value));
    const values=slice.map(r=>({strike:r[2],observed:r[3],sabr:r[4]}));
    const skew=db.skew.find(r=>r.date===slice[0][0]&&r.days===slice[0][1]);
    $("smileArea").innerHTML=plot("smile",["Observed IV","SABR fit"])+'<p class="note">'+(slice[0][7]?"Passed the sampled grid checks.":"Excluded from usable surfaces after a calendar check.")+'</p>'+
      (skew?explain("Risk reversal compares call and put volatility. Butterfly measures how much higher or lower the outer strikes sit relative to the center.")+facts([["ATM IV",pct(skew.atm_iv)],["Risk reversal",pct(skew.risk_reversal)],["Butterfly",pct(skew.butterfly)],["Wing strikes","±3% of forward"]]):"")+
      '<details><summary>Compare fitted prices by strike</summary>'+table(["Strike","Observed IV","SABR IV","Call midpoint","Heston call"],slice.map(r=>[num(r[2],0),pct(r[3]),pct(r[4]),money(r[5],2),money(r[6],2)]))+'</details>';
    chart("smile",values,["observed","sabr"],n=>pct(n,1),{strikes:true,labels:["Observed","SABR"]});
  }
  function chooseDay(){
    const terms=[...new Set(db.surfaces.filter(r=>r[0]===$("sampleDay").value).map(r=>r[1]))];
    $("expiry").innerHTML=options(terms.map(d=>[d,d+" days"]),terms[0]);showSmile();
  }
  $("sampleDay").onchange=chooseDay;$("expiry").onchange=showSmile;chooseDay();
}
function monitor(){
  const days=db.history.filter(r=>r.atm_iv!=null);
  const byDate=new Map(db.sessions.map(r=>[r.date,r]));
  const last=days.at(-1);
  $("content").innerHTML='<section class="card"><div class="row"><h2>SPX market snapshot</h2>'+dropdown("marketDay","Quote date",days.slice().reverse().map(x=>[x.date,date(x.date)]),last.date)+'</div><div id="marketData"></div></section>'+
    card("Historical implied volatility",plot("rankPlot",["ATM implied volatility","252-session high"]))+
    card("Market coverage",table(["Instrument","First session","Last session","Sessions"],Object.entries(db.markets).map(([name,m])=>[name,date(m.ledger[0].date),date(m.ledger.at(-1).date),m.ledger.length])));
  const update=()=>{
    const dt=$("marketDay").value;
    const row=days.find(r=>r.date===dt);
    const terms=db.term.filter(r=>r.QUOTE_DATE===dt);
    const rates=byDate.get(dt);
    $("marketData").innerHTML=explain("ATM IV estimates volatility near the forward. Rank places it between the year’s low and high. Percentile tells you how often the observation was at or below this level. The expiry table shows how expectations vary with time.")+facts([["SPX",num(rates.spot)],["VIX",num(rates.vix_close)],["Prior Treasury rate",pct(rates.rate)],["ATM IV",pct(row.atm_iv)],["IV rank",pct(row.iv_rank)],["IV percentile",pct(row.iv_percentile)]])+
      '<h3>Near-forward expiries</h3>'+table(["Expiry","Days","Strike","Forward","Implied volatility"],terms.map(t=>[date(t.EXPIRE_DATE),t.days,num(t.STRIKE,0),num(t.forward),pct(t.atm_iv)]));
  };
  $("marketDay").onchange=update;update();
  chart("rankPlot",days,["atm_iv","trailing_high"],n=>pct(n,1),{labels:["ATM IV","High"]});
}
