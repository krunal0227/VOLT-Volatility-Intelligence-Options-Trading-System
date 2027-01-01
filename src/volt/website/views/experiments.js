function experiments(){
  const account=db.portfolio;
  const entries=db.allocation.filter(r=>r.status==="filled");
  const last=account.at(-1);
  const peak=Math.max(...account.map(r=>r.positions));
  $("content").innerHTML=(hosted ? "" : card("Research runs",'<p class="note">The supervisor records each run, model choice and decision on paper trading. The active results reflect the most recent completed run.</p>'+
    table(["Run","Completed (UTC)","Model","Trades","Excess","Sharpe","Paper trading"],[...db.experiments].reverse().map(r=>[r.run,r.utc.slice(0,19).replace("T"," "),r.model,r.trades,pct(r.annual_excess),num(r.sharpe),r.approved?"Eligible":"Blocked"]))))+
    card("Order decisions · SPX",'<p class="note">Entry checks cover contract identity, quote quality, margin and the 2% stress limit. Each order is limited to one straddle.</p>'+
    (db.decisions.some(r=>!r.approved)?'<div class="toolbar">'+dropdown("approval","Order decision",[["all","All orders"],["approved","Approved"],["rejected","Rejected"]],"all")+'</div>':explain("All "+db.decisions.length+" submitted orders passed the entry checks."))+'<div id="orders"></div>')+
    card("Multi-position paper account",'<p class="note">Historical replay · SPY, QQQ and IWM · '+date(account[0].date)+' – '+date(last.date)+'. Equal-weight trailing and EWMA signals, pooled cash and a shared risk budget. IWM is unhedged. Ending equity includes cash interest.</p>'+
    facts([["Ending equity",money(last.equity,2)],["Cash benchmark",money(last.cash_benchmark,2)],["P&L vs cash",colored(last.excess,n=>money(n,2))],["Peak positions",peak],["Entries",entries.length],["Sessions",account.length]])+
    plot("bookEquity",["Paper equity","Cash benchmark"])+(hosted ? "" : '<div class="row"><a href="../11_portfolio/ledger.csv" download>Daily ledger</a><a href="../11_portfolio/positions.csv" download>Positions</a><a href="../11_portfolio/fills.csv" download>Fills</a><a href="../11_portfolio/orders.csv" download>Orders</a></div>'))+
    card("Paper order replay",'<p class="note">Historical example with a fixed entry hedge, a five-session holding period and the same pre-trade risk limits.</p>'+
    table(["Date","Side","Call","Put","Hedge units","Cash balance"],db.paper.map(r=>[date(r.date),r.side,money(r.call,2),money(r.put,2),num(r.hedge_units,3),money(r.cash,2)])))+
    card("Execution costs",'<p class="note">The strategy uses quoted bid and ask prices. The sensitivity test doubles trading costs.</p>'+
    table(["Scenario","Trades","Costs","Annual excess","Drawdown"],db.spx.filter(r=>["strategy","double_cost"].includes(r.name)).map(r=>[labels[r.name],r.trades,money(r.fees),pct(r.annual_excess),pct(r.max_drawdown)])));
  const filter=()=>{const choice=$("approval")?.value||"all";
    const list=db.decisions.filter(r=>choice==="all"||r.approved===(choice==="approved"));
    pager("orders",list,records=>table(["Date","Strike","Side","Margin","Stress loss","Result"],records.map(r=>[date(r.date),num(r.strike,0),r.direction>0?"Long":"Short",money(r.margin),money(r.stress_loss),r.reason])));
  };
  if($("approval"))$("approval").onchange=filter;
  filter();
  chart("bookEquity",account,["equity","cash_benchmark"],n=>"$"+num(n/1000,0)+"k",{labels:["Equity","Cash"],fill:true,tooltip:n=>money(n,2)});
}
