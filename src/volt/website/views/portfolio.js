function tradeTable(trades){
  return table(["Entry","Position","Strike","Expiry","Exit","Costs","P&L vs cash",""],trades.map(t=>[
    date(t.entry),'<span class="pill '+(t.direction>0?"long":"short")+'">'+(t.direction>0?"Long":"Short")+"</span>",
    num(t.strike,symbol==="SPX"?0:2),date(t.expiry),date(t.exit),money(t.spread_cost+t.commission+t.hedge_cost,2),
    colored(t.pnl,n=>money(n,2)),'<button aria-label="Inspect trade on '+date(t.entry)+'" data-trade="'+market().trades.indexOf(t)+'" class="link">'+icon("right")+'</button>'
  ]),"trade-table");
}
function overview(){
  const m=market(),s=summary(),last=m.ledger.at(-1);
  const income=s.interest, items=[["Cash interest",income],["Hedge P&L",s.hedge_pnl],["Option P&L",s.option_pnl],["Trading costs",-s.fees]];
  const max=Math.max(...items.map(i=>Math.abs(i[1])));
  const years=[...new Set(m.ledger.map(row=>row.date.slice(0,4)))];
  const dates=[["All","All"],...years.map(y=>[y,y])];
  $("content").innerHTML='<div class="metrics">'+
    metric("Ending equity",money(last.equity),colored(s.net_dollars)+" net P&L")+
    metric("Annual return",pct(s.annual_return),"Compounded return")+
    metric("Excess return",signed(s.annual_excess,n=>pct(n,3)),"Annualised vs cash",tone(s.annual_excess))+
    metric("Max drawdown",pct(s.max_drawdown),"Peak-to-trough decline")+'</div>'+
    '<div class="insight">'+symbol+' finished <b>'+money(Math.abs(last.excess))+' '+(last.excess<0?"behind":"ahead of")+' cash</b> across '+s.trades+' trades. '+(symbol==="SPX"?"Interest on cash accounted for the gain.":"The confidence interval for excess return includes zero.")+'</div>'+
    '<div class="grid"><section class="card"><div class="row"><h2>Equity curve</h2>'+tabs("range",dates,period)+'</div>'+
    plot("equity",["Strategy","Cash benchmark"])+'</section>'+
    card("P&L breakdown",'<div class="note">Full period · USD</div><div class="bars">'+items.map(([label,value])=>
      '<div><div class="bar-title">'+label+'<b class="'+tone(value)+'">'+signed(value)+'</b></div><div class="track"><i class="'+(value<0?"loss":"")+'" style="width:'+100*Math.abs(value)/max+'%"></i></div></div>').join("")+
      '</div><div class="total">Net P&L <b class="'+tone(s.net_dollars)+'">'+signed(s.net_dollars)+'</b></div>')+'</div>'+
    '<section class="card"><div class="row"><h2>Recent trades</h2>'+link("trades","View all "+m.trades.length+" trades")+'</div>'+explain(reading["Trade history"])+tradeTable(m.trades.slice(-5).reverse())+'</section>';
  const applyRange=()=>{
    const series=m.ledger.filter(row=>period==="All"||row.date.startsWith(period));
    chart("equity",series,["equity","cash"],n=>n==null?"—":"$"+num(n/1000,0)+"k",{labels:["Strategy","Cash"],fill:true,tooltip:n=>money(n,2)});
  };
  $("range").onclick=e=>{
    const btn=e.target.closest("button");if(!btn)return;
    period=btn.dataset.value;
    for(const item of $("range").children){item.classList.toggle("selected",item===btn);item.setAttribute("aria-pressed",item===btn)}
    chartCleanup.pop()();applyRange();
  };
  applyRange();
}

function detail(title,body){
  $("detailBody").innerHTML='<div class="row"><h2 id="detailTitle">'+title+'</h2><button class="close" aria-label="Close">'+icon("close")+'</button></div>'+body;
  $("detailBody").querySelector(".close").onclick=()=>$("detail").close();
  $("detail").showModal();
}
function facts(pairs){return '<div class="detailgrid">'+pairs.map(([name,value])=>'<div><span>'+name+'</span><b>'+value+'</b></div>').join("")+'</div>'}
function showTrade(index,book=market()){
  const t=book.trades[index];
  detail((book===db.markets.SPX?"SPX":symbol)+" · "+(t.direction>0?"Long":"Short")+" straddle",facts([
    ["Signal",date(t.signal_date)],["Expiry",date(t.expiry)],["Strike",num(t.strike,2)],
    ["P&L vs cash",colored(t.pnl,n=>money(n,2))],["Forecast",pct(t.forecast)],["Implied",pct(t.implied)]
  ])+'<h3>Executed prices</h3>'+table(["Session","Side","Call","Put","Cash flow"],t.fills.map(f=>[date(f.date),f.side,money(f.call,2),money(f.put,2),money(f.option_cashflow,2)]))+
    '<h3>Attribution</h3>'+facts([["Option P&L",money(t.option_pnl,2)],["Hedge P&L",money(t.hedge_pnl,2)],["Spreads",money(-t.spread_cost,2)],["Commissions",money(-t.commission,2)],["Hedge costs",money(-t.hedge_cost,2)],["Financing",money(t.financing,2)]])+
    '<p class="note compact">Prices are per underlying unit. Cash flows use the 100 multiplier. P&L includes financing relative to the daily cash benchmark.</p>');
}
function pager(id,list,renderer,limit=15){
  let start=0;
  function refresh(){
    $(id).innerHTML=list.length?renderer(list.slice(start,start+limit))+
      '<div class="pagination"><span class="small">'+(start+1)+'–'+Math.min(start+limit,list.length)+' of '+list.length+'</span><div class="actions"><button class="secondary" id="prev" '+(start?"":"disabled")+'>Previous</button><button class="secondary" id="next" '+(start+limit<list.length?"":"disabled")+'>Next</button></div></div>':'<p class="empty">No matching records</p>';
    if(list.length){$("prev").onclick=()=>{start-=limit;refresh()};$("next").onclick=()=>{start+=limit;refresh()}}
  }
  refresh();
}
function trades(){
  const list=market().trades;
  $("content").innerHTML=card("Trade history",'<div class="toolbar">'+search("query","Search date or strike")+
    dropdown("sideFilter","Position",[["all","All positions"],["1","Long"],["-1","Short"]],"all")+
    dropdown("sort","Sort trades",[["new","Most recent"],["best","Highest P&L"],["worst","Lowest P&L"]],"new")+
    '<span id="tradeCount" class="small"></span></div><div id="tradeList"></div>')+
    (symbol==="SPX"?card("Skipped orders and missing marks",table(["Session","Reason"],db.gaps.map(r=>[date(r.date),r.reason]))):"");
  function filter(){
    const q=$("query").value.trim().toLowerCase(),side=$("sideFilter").value;
    const filtered=list.filter(t=>(side==="all"||String(t.direction)===side)&&[t.entry,t.exit,t.expiry,t.strike,date(t.entry)].join(" ").toLowerCase().includes(q));
    filtered.sort((a,b)=>$("sort").value==="best"?b.pnl-a.pnl:$("sort").value==="worst"?a.pnl-b.pnl:b.entry.localeCompare(a.entry));
    $("tradeCount").textContent=filtered.length+" trades";
    pager("tradeList",filtered,tradeTable,12);
  }
  $("query").oninput=$("sideFilter").onchange=$("sort").onchange=filter;filter();
}
function comparisons(rows){
  return table(["Scenario","Trades","Annual return","Excess","Sharpe","Drawdown","95% interval"],rows.map(r=>[
    labels[r.name||r.variant]||r.name,num(r.trades,0),pct(r.annual_return),colored(r.annual_excess,n=>pct(n,3)),num(r.sharpe),pct(r.max_drawdown),
    pct(r.ci_low)+" to "+pct(r.ci_high)
  ]));
}
function performance(){
  const m=market(),s=summary();
  $("content").innerHTML='<div class="metrics">'+metric("Sharpe ratio",num(s.sharpe),"Daily excess returns")+metric("Trades",s.trades,"Closed positions")+metric("Trading costs",money(s.fees),"Spreads, fees and hedging")+metric("Peak margin",pct(s.peak_margin),"Share of equity")+'</div>'+
    '<div class="grid equal">'+card("Drawdown",plot("drawdown",["Strategy"]))+card("Performance vs cash",plot("excess",["Equity difference"]))+'</div>'+
    card("Strategy comparison",'<p class="note">Annualised returns and 95% block bootstrap intervals for excess return.</p>'+comparisons(dataset()))+
    card("ETF transfer test",'<p class="note">2024–2025 · The same forecast rule with vendor implied volatility. IWM uses unhedged positions because dividend records are missing.</p>'+
    table(["Market","Hedge","Trades","Annual excess","95% interval"],db.etf.filter(r=>r.variant==="strategy").map(r=>[r.symbol,r.hedged?"Shares":"None",r.trades,colored(r.annual_excess,n=>pct(n,3)),pct(r.ci_low)+" to "+pct(r.ci_high)])))+
    card("SPX validation · 2015–2020",'<p class="note">Nine configurations ranked by Sharpe ratio. The selected rule used trailing volatility and a one-point threshold.</p>'+
    table(["Model","Threshold","Trades","Sharpe","Annual excess","Drawdown"],[...db.validation].sort((a,b)=>b.sharpe-a.sharpe).map(r=>[labels[r.name.split("_")[0]],pct(+r.name.split("_")[1],0),r.trades,num(r.sharpe),pct(r.annual_excess),pct(r.max_drawdown)])))+
    card("SPX spread studies · 2015–2020",'<p class="note">Exploratory five-session replays with overlapping positions and complete quote pairs. Totals exclude financing and hedging. Vertical buys the near-spot call and sells a higher strike. Butterfly buys both wings and sells two center calls.</p>'+
    table(["Study","Trades","Gross P&L","Costs","Net P&L","Median trade"],db.spreads.map(r=>[r.study[0].toUpperCase()+r.study.slice(1),r.trades,money(r.gross),money(r.costs),colored(r.net),money(r.median)])));
  chart("drawdown",m.ledger,["drawdown"],n=>pct(n,1),{labels:["Drawdown"],fill:true});
  chart("excess",m.ledger,["excess"],n=>money(n),{labels:["Excess"]});
}
