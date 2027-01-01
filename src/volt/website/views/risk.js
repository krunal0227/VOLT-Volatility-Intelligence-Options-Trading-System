function risk(){
  const med=field=>{const list=db.risk.map(r=>r[field]).sort((a,b)=>a-b);return (list[Math.floor((list.length-1)/2)]+list[Math.floor(list.length/2)])/2};
  $("content").innerHTML='<div class="metrics">'+metric("Historical VaR",money(med("historical_var")),"Median · 99% confidence")+
    metric("Expected shortfall",money(med("historical_es")),"Median tail loss")+metric("Monte Carlo VaR",money(med("monte_carlo_var")),"Median · 10,000 draws")+
    metric("Stress loss",money(med("stress_loss")),"Median worst scenario")+'</div>'+
    card("Entry risk",plot("riskChart",["Historical VaR","Expected shortfall"]))+
    '<section class="card"><div class="row"><h2>Stress scenarios</h2>'+dropdown("riskDate","Entry date",db.risk.map(r=>[r.date,date(r.date)]),db.risk.at(-1).date)+'</div><div id="scenarios"></div></section>'+
    card("Risk by entry",table(["Entry","Delta-normal VaR","Historical VaR","Historical ES","Monte Carlo VaR","Monte Carlo ES","Stress loss"],db.risk.map(r=>[date(r.date),...["delta_normal_var","historical_var","historical_es","monte_carlo_var","monte_carlo_es","stress_loss"].map(k=>money(r[k]))])));
  chart("riskChart",db.risk,["historical_var","historical_es"],n=>money(n),{labels:["VaR","ES"]});
  const update=()=>{
    const entry=$("riskDate").value;
    const risk=db.risk.find(r=>r.date===entry),exp=db.exposures.find(r=>r.date===entry);
    const reverse=db.reverse.filter(r=>r.entry===entry);
    $("scenarios").innerHTML=explain("Each row changes the index and volatility together. Positive values mean losses. Reverse stress asks how far the index would need to move to lose 2% of equity at fixed volatility.")+table(["Index move","Volatility shift","Estimated loss"],db.stress.filter(r=>r.entry===entry).map(r=>[signed(r.spot_change,n=>pct(n,0)),signed(r.vol_change,n=>pct(n,0)),money(r.loss,2)]))+
      '<h3>Reverse stress · 2% loss threshold</h3>'+facts(reverse.map(r=>[r.direction==="down"?"Index decline":"Index rise",r.breached?pct(r.spot_move):"Outside ±50%"]))+
      '<h3>Exposure at entry</h3>'+explain("Delta includes the hedge. Gamma measures the change in delta, theta measures time decay and vega measures sensitivity to volatility. The liquidation spread estimates the cost of closing at quoted prices.")+facts([["Parametric VaR",money(risk.parametric_var)],["Parametric ES",money(risk.parametric_es)],
        ["Liquidation spread",money(exp.liquidation_spread,2)],["Positive market value",money(exp.positive_market_value)],
        ...["delta","gamma","vega","theta","rho","vanna","volga","charm"].map(k=>[k[0].toUpperCase()+k.slice(1),num(exp[k],3)])]);
  };
  $("riskDate").onchange=update;update();
}
