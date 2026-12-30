"use strict";
const hosted = Boolean(window.research);
const db = hosted ? window.research : JSON.parse(document.getElementById("dataset").textContent);
const projectName = document.title;
const fileURL = path => (hosted ? "./" : "../") + path;
const $ = id => document.getElementById(id);
const glyphs = {
  overview:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  performance:'<path d="M3 20h18M5 16v-5m6 5V4m6 12V8"/>',
  trades:'<path d="M3 7h17l-4-4m5 14H4l4 4"/>',
  volatility:'<path d="M2 12h4l3-8 5 16 3-8h5"/>',
  risk:'<path d="M12 2l8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5zM9 12l2 2 4-5"/>',
  files:'<path d="M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  methods:'<path d="M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/>',
  market:'<path d="M3 18h18M4 14l5-6 4 4 7-8M15 4h5v5"/>',
  arrow:'<path d="M3 12h18m-6-6 6 6-6 6"/>',
  search:'<circle cx="10" cy="10" r="6.7"/><path d="M15 15l6 6"/>',
  close:'<path d="M5 5l14 14M19 5L5 19"/>',
  menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',
  right:'<path d="M9 6l6 6-6 6"/>'
};
const icon = name => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+glyphs[name]+'</svg>';
glyphs.monitor=glyphs.market;
glyphs.pricing='<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M8 6h8M8 11h1m3 0h1m3 0h1M8 15h1m3 0h1m3 0h1M8 19h1m3 0h1m3 0h1"/>';
glyphs.experiments='<path d="M9 3h6m-5 0v6L4 19q0 2 2 2h12q2 0 2-2L14 9V3M8 14h8"/>';
const sections = {about:"About the project",overview:"Portfolio overview",monitor:"Market monitor",pricing:"Pricing lab",performance:"Performance",trades:"Trade journal",volatility:"Volatility lab",risk:"Risk analysis",experiments:"Experiments",files:"Research files",methods:"Methodology"};
glyphs.about='<path d="M3 18V6l9-4 9 4v12l-9 4zM3 6l9 4 9-4M12 10v12"/>';
const colors = ["#137864","#ce8f2a","#446ba7","#cb556d"];
const num = (n,d=2) => n==null || !Number.isFinite(n) ? "—" : n.toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const money = (n,d=0) => n==null ? "—" : (n<0?"−":"")+"$"+num(Math.abs(n),d);
const pct = (n,d=2) => n==null?"—":num(100*n,d)+"%";
const signed = (n,format=money) => n>0?"+"+format(n):format(n);
const tone = n => n>0?"positive":n<0?"negative":"";
const colored = (n,format=money) => '<span class="'+tone(n)+'">'+signed(n,format)+'</span>';
const date = n => new Date(n+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
const esc = v=>String(v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const table = (head,rows,cls="") => '<div class="scroll '+cls+'"><table><thead><tr>'+head.map(h=>"<th>"+h+"</th>").join("")+'</tr></thead><tbody>'+rows.map(r=>"<tr>"+r.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+"</tbody></table></div>";
const card = (title,body) => '<section class="card"><h2>'+title+'</h2>'+body+'</section>';
const metric = (label,value,hint,cls="") => '<div class="metric"><div class="label">'+label+'</div><div class="value '+cls+'">'+value+'</div><div class="hint">'+hint+'</div></div>';
const link = (section,label) => '<button class="link" data-page="'+section+'">'+label+icon("arrow")+'</button>';
const options = (items,chosen) => items.map(([v,label])=>'<option value="'+esc(v)+'" '+(v===chosen?"selected":"")+'>'+esc(label)+'</option>').join("");
const dropdown = (id,label,items,chosen) => '<label class="control"><select id="'+id+'" aria-label="'+label+'">'+options(items,chosen)+'</select></label>';
const tabs = (id,items,active) => '<div class="seg" id="'+id+'">'+items.map(([v,l])=>'<button data-value="'+v+'" class="'+(v===active?"selected":"")+'" aria-pressed="'+(v===active)+'">'+l+'</button>').join("")+'</div>';
const search = (id,placeholder) => '<label class="field">'+icon("search")+'<input id="'+id+'" type="search" placeholder="'+placeholder+'" aria-label="'+placeholder+'"></label>';
const plot = (id,labels) => '<div class="legend">'+labels.map((l,i)=>'<span><i style="--color:'+colors[i]+'" class="'+(i===1?"dash":"")+'"></i>'+l+'</span>').join("")+'</div><div class="plot"><canvas id="'+id+'" tabindex="0" aria-label="Interactive '+labels.join(" and ")+' chart"></canvas><div class="tip" hidden></div></div>';
const groupNames = ["Market data","Models","Forecasts","Validation","SPX","Risk","Cross-market","ETF","Reports","Verification","Paper portfolio"];
const labels = {strategy:"Strategy",cash:"Cash",long:"Always long",short:"Always short",double_cost:"Double costs",delayed:"Delayed entry",alternate_days:"Alternate-day hedge",unhedged:"Unhedged",trailing:"Trailing 21 days",ewma:"EWMA",garch:"GARCH",implied:"Implied",vix:"VIX"};
let symbol="SPX", page="overview", period="All", exportPath="", chartCleanup=[];
const market = ()=>db.markets[symbol];
const summary = ()=>symbol==="SPX"?db.spx[0]:db.etf.find(x=>x.symbol===symbol&&x.variant==="strategy");
const dataset = ()=>symbol==="SPX"?db.spx:db.etf.filter(x=>x.symbol===symbol);
const tradePath = ()=>symbol==="SPX"?"05_spx/trades.csv":"08_etf/"+symbol+"/trades.csv";
const ledgerPath = ()=>symbol==="SPX"?"05_spx/strategy_ledger.csv":"08_etf/"+symbol+"/strategy_ledger.csv";
$("nav").innerHTML=Object.entries(sections).map(([k,v],i)=>(i===0?'<p class="nav-label">Workspace</p>':k==="experiments"?'<p class="nav-label second">Project</p>':"")+'<button data-page="'+k+'">'+icon(k)+(k==="overview"?"Overview":v)+'</button>').join("");
$("menu").innerHTML=icon("menu");
$("symbolIcon").innerHTML=icon("market");
$("export").innerHTML=icon("download")+"Export CSV";
$("export").onclick=()=>{const a=document.createElement("a");if(hosted)return window.downloadReport(exportPath);a.href=fileURL(exportPath);a.download=exportPath.split("/").pop();a.click()};
$("symbol").onchange=e=>{symbol=e.target.value;period="All";render()};
$("menu").onclick=()=>{document.body.classList.toggle("open");$("menu").setAttribute("aria-expanded",document.body.classList.contains("open"))};
document.addEventListener("click",e=>{
  const action=e.target.closest("[data-page]");
  if(action){if(page===action.dataset.page)window.scrollTo(0,0);location.hash=action.dataset.page;document.body.classList.remove("open");$("menu").setAttribute("aria-expanded","false")}
  else if(!e.target.closest("aside,#menu")){document.body.classList.remove("open");$("menu").setAttribute("aria-expanded","false")}
  const trade=e.target.closest("[data-trade]");
  if(trade) showTrade(Number(trade.dataset.trade),trade.closest(".case")?db.markets.SPX:market());
});
window.addEventListener("hashchange",()=>{render();window.scrollTo(0,0)});
function chart(id,rows,series,formatter,settings={}){
  const canvas=$(id),ctx=canvas.getContext("2d"),tip=canvas.nextElementSibling;
  const values=rows.flatMap(row=>series.map(s=>row[s])).filter(Number.isFinite);
  let width,height,point=null;
  function draw(){
    const box=canvas.getBoundingClientRect(),ratio=window.devicePixelRatio||1;
    width=box.width;height=box.height;
    if(!width||!height||!values.length)return;
    canvas.width=width*ratio;canvas.height=height*ratio;
    ctx.scale(ratio,ratio);
    const left=width<420?52:62,top=12,bottom=height-28,right=width-14;
    const low=Math.min(...values),high=Math.max(...values),span=high-low||1;
    const step=10**Math.floor(Math.log10(span/4));
    const gap=[1,2,2.5,5,10].map(x=>x*step).find(x=>x>=span/4);
    const min=Math.floor(low/gap)*gap,max=Math.ceil(high/gap)*gap;
    const x=i=>left+(right-left)*i/Math.max(1,rows.length-1);
    const y=v=>bottom-(v-min)/(max-min)*(bottom-top);
    ctx.font="11px -apple-system, sans-serif";ctx.fillStyle="#81899b";ctx.textBaseline="middle";
    ctx.textAlign="right";
    for(let v=min;v<=max+gap/10;v+=gap){
      ctx.strokeStyle="#e9ecf3";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));ctx.stroke();
      ctx.fillText(formatter(v),left-10,y(v));
    }
    const count=Math.min(width<480?4:7,rows.length);
    for(let i=0;i<count;i++){
      const idx=Math.round(i*(rows.length-1)/Math.max(1,count-1));
      const stamp=rows[idx].date;
      const text=settings.strikes?num(rows[idx].strike,0):new Date(stamp+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",year:"2-digit",timeZone:"UTC"});
      ctx.textAlign=i===0?"left":i===count-1?"right":"center";
      ctx.fillText(text,x(idx),height-10);
    }
    series.forEach((field,j)=>{
      let started=false;ctx.beginPath();
      rows.forEach((row,i)=>{
        if(!Number.isFinite(row[field]))return;
        if(!started){ctx.moveTo(x(i),y(row[field]));started=true}else ctx.lineTo(x(i),y(row[field]));
      });
      ctx.strokeStyle=colors[j];ctx.lineWidth=j===0?2.25:1.8;ctx.lineJoin="round";ctx.lineCap="round";
      ctx.setLineDash(j===1?[5,5]:[]);ctx.stroke();ctx.setLineDash([]);
      if(j===0&&settings.fill){
        const fill=ctx.createLinearGradient(0,top,0,bottom);
        fill.addColorStop(0,"rgba(103,81,235,.22)");fill.addColorStop(1,"rgba(103,81,235,.015)");
        ctx.lineTo(right,bottom);ctx.lineTo(left,bottom);ctx.closePath();ctx.fillStyle=fill;ctx.fill();
      }
    });
    if(point!==null){
      const row=rows[point],at=x(point);
      ctx.strokeStyle="#a4a9bc";ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(at,top);ctx.lineTo(at,bottom);ctx.stroke();ctx.setLineDash([]);
      series.forEach((field,j)=>{if(!Number.isFinite(row[field]))return;ctx.beginPath();ctx.arc(at,y(row[field]),4,0,Math.PI*2);ctx.fillStyle=colors[j];ctx.fill();ctx.strokeStyle="#fff";ctx.stroke()});
      tip.innerHTML="<b>"+(settings.strikes?"Strike "+num(row.strike,0):date(row.date))+"</b>"+series.map((field,j)=>'<div><span>'+settings.labels[j]+'</span>'+formatter(row[field])+'</div>').join("");
      tip.hidden=false;tip.style.left=Math.max(0,Math.min(width-tip.offsetWidth,at+14+tip.offsetWidth>width?at-tip.offsetWidth-14:at+14))+"px";
      tip.style.top="12px";
    }else tip.hidden=true;
  }
  canvas.onpointermove=e=>{const x=e.clientX-canvas.getBoundingClientRect().left;const left=width<420?52:62;
    point=Math.max(0,Math.min(rows.length-1,Math.round((x-left)/(width-14-left)*(rows.length-1))));draw()};
  canvas.onpointerleave=canvas.onblur=()=>{point=null;draw()};
  canvas.onkeydown=e=>{if(["ArrowRight","ArrowLeft"].includes(e.key)){e.preventDefault();point=Math.min(rows.length-1,Math.max(0,(point??0)+(e.key==="ArrowRight"?1:-1)));draw()}};
  const resize=new ResizeObserver(draw);resize.observe(canvas);chartCleanup.push(()=>resize.disconnect());draw();
}
function tradeTable(trades){
  return table(["Entry","Position","Strike","Expiry","Exit","Costs","P&L vs cash",""],trades.map(t=>[
    date(t.entry),'<span class="pill '+(t.direction>0?"long":"short")+'">'+(t.direction>0?"Long":"Short")+"</span>",
    num(t.strike,symbol==="SPX"?0:2),date(t.expiry),date(t.exit),money(t.spread_cost+t.commission+t.hedge_cost,2),
    colored(t.pnl,n=>money(n,2)),'<button aria-label="Inspect trade on '+date(t.entry)+'" data-trade="'+market().trades.indexOf(t)+'" class="link">'+icon("right")+'</button>'
  ]));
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
    '<div class="grid"><section class="card"><div class="row"><h2>Equity curve</h2>'+tabs("range",dates,period)+'</div>'+
    plot("equity",["Strategy","Cash benchmark"])+'</section>'+
    card("P&L breakdown",'<div class="note">Full period · USD</div><div class="bars">'+items.map(([label,value])=>
      '<div><div class="bar-title">'+label+'<b class="'+tone(value)+'">'+signed(value)+'</b></div><div class="track"><i class="'+(value<0?"loss":"")+'" style="width:'+100*Math.abs(value)/max+'%"></i></div></div>').join("")+
      '</div><div class="total">Net P&L <b class="'+tone(s.net_dollars)+'">'+signed(s.net_dollars)+'</b></div>')+'</div>'+
    '<section class="card"><div class="row"><h2>Recent trades</h2>'+link("trades","View all "+m.trades.length+" trades")+'</div>'+tradeTable(m.trades.slice(-5).reverse())+'</section>';
  const applyRange=()=>{
    const series=m.ledger.filter(row=>period==="All"||row.date.startsWith(period));
    chart("equity",series,["equity","cash"],n=>n==null?"—":"$"+num(n/1000,0)+"k",{labels:["Strategy","Cash"],fill:true});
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
      (skew?facts([["ATM IV",pct(skew.atm_iv)],["Risk reversal",pct(skew.risk_reversal)],["Butterfly",pct(skew.butterfly)],["Wing strikes","±3% of forward"]]):"")+
      '<details><summary>Compare fitted prices by strike</summary>'+table(["Strike","Observed IV","SABR IV","Call midpoint","Heston call"],slice.map(r=>[num(r[2],0),pct(r[3]),pct(r[4]),money(r[5],2),money(r[6],2)]))+'</details>';
    chart("smile",values,["observed","sabr"],n=>pct(n,1),{strikes:true,labels:["Observed","SABR"]});
  }
  function chooseDay(){
    const terms=[...new Set(db.surfaces.filter(r=>r[0]===$("sampleDay").value).map(r=>r[1]))];
    $("expiry").innerHTML=options(terms.map(d=>[d,d+" days"]),terms[0]);showSmile();
  }
  $("sampleDay").onchange=chooseDay;$("expiry").onchange=showSmile;chooseDay();
}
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
    $("scenarios").innerHTML=table(["Index move","Volatility shift","Estimated loss"],db.stress.filter(r=>r.entry===entry).map(r=>[signed(r.spot_change,n=>pct(n,0)),signed(r.vol_change,n=>pct(n,0)),money(r.loss,2)]))+
      '<h3>Reverse stress · 2% loss threshold</h3>'+facts(reverse.map(r=>[r.direction==="down"?"Index decline":"Index rise",r.breached?pct(r.spot_move):"Outside ±50%"]))+
      '<h3>Exposure at entry</h3>'+facts([["Parametric VaR",money(risk.parametric_var)],["Parametric ES",money(risk.parametric_es)],
        ["Liquidation spread",money(exp.liquidation_spread,2)],["Positive market value",money(exp.positive_market_value)],
        ...["delta","gamma","vega","theta","rho","vanna","volga","charm"].map(k=>[k[0].toUpperCase()+k.slice(1),num(exp[k],3)])]);
  };
  $("riskDate").onchange=update;update();
}

function files(){
  const categories=groupNames.map((g,i)=>[String(i+1).padStart(2,"0"),g]).filter(([key])=>db.files.some(([name])=>name.startsWith(key)));
  $("content").innerHTML=card("Results library",'<div class="toolbar">'+search("query","Search file or folder")+
    dropdown("category","Folder",[["all","All folders"],...categories],"all")+'<span class="small" id="fileCount"></span></div><div id="fileList"></div>')+
    (hosted ? card("Data sources",'<p class="note">OptionsDX · Cboe · FRED · Philipp D. Dubach ETF histories</p>') :
      card("Source data",'<p class="note">Inputs used for this run. Large market files open from the project folder.</p>'+table(["Input",""],db.sources.map(path=>[esc(path),'<a href="../../'+esc(path)+'">Open file '+icon("right")+'</a>']))));
  const size=b=>b>=1048576?num(b/1048576,1)+" MB":num(b/1024,1)+" KB";
  function filter(){
    const q=$("query").value.toLowerCase().trim(),cat=$("category").value;
    const result=db.files.filter(([path])=>(cat==="all"||path.startsWith(cat))&&path.toLowerCase().includes(q));
    $("fileCount").textContent=result.length+" files";
    pager("fileList",result,records=>table(["File","Folder","Size",""],records.map(([path,bytes,sample])=>{
      const pieces=path.split("/"),group=groupNames[Number(path.slice(0,2))-1]||"Guide";
      const name=pieces.pop();
      return ['<div class="file-name">'+esc(name)+'</div><div class="small">'+esc(pieces.join("/"))+'</div>',group,size(bytes),
        '<div class="file-action">'+(sample?'<button class="link" data-preview="'+esc(path)+'">Preview</button>':"")+
        '<a href="'+esc(fileURL(path))+'" download aria-label="Download '+esc(name)+'">'+icon("download")+'Download</a></div>'];
    }),"files"),15);
  }
  $("fileList").onclick=e=>{
    const button=e.target.closest("[data-preview]");
    if(!button)return;
    const [path,,data]=db.files.find(f=>f[0]===button.dataset.preview);
    const value=v=>v==null?"—":esc(String(v).replace("T00:00:00.000",""));
    detail(esc(path.split("/").pop()),'<p class="note">'+esc(path)+' · First '+data.data.length+' rows</p>'+
      table(data.columns.map(esc),data.data.map(row=>row.map(value)))+
      '<div class="pagination"><a class="primary" href="'+esc(fileURL(path))+'" download>'+icon("download")+'Download file</a></div>');
  };
  $("query").oninput=$("category").onchange=filter;filter();
}
function methods(){
  $("content").innerHTML='<section class="card"><div class="prose">'+
    '<h2>Strategy and selection</h2><p>VOLT tests whether forecast volatility differs enough from option-implied volatility to cover execution costs. It uses a 21-session forecast and a one-point threshold. The 2015–2020 validation selected the highest Sharpe ratio from nine candidates. The inspected 2021–2023 SPX evaluation fell short of the paper-trading criteria.</p>'+
    '<h2>Trade construction</h2><p>The first session of each week supplies the signal. The strategy selects an expiry 25–35 calendar days away, near 30 days, with a strike close to the implied forward for SPX or spot for ETFs. It sells a straddle when implied volatility exceeds the forecast by more than one point and buys when the forecast exceeds implied volatility by more than one point. Entry uses the next session and exit follows five trading sessions. Missing exit quotes defer the exit.</p>'+
    '<h2>Capital and costs</h2><p>The simulation starts with '+money(db.capital)+' and uses one straddle at a time. Purchases use the ask and sales use the bid. Each leg costs $1.50 per side. Hedge turnover costs one basis point. Cash earns the last available one-month Treasury rate. SPX uses a synthetic index hedge with zero dividends. SPY and QQQ use fractional shares and recorded dividends. IWM uses unhedged positions.</p>'+
    '<h2>Reading the results</h2><p>Annual return compounds account equity. Annual excess is the mean daily return above cash multiplied by 252. Trade P&L subtracts the benchmark interest accrued on opening equity over the trade. The 95% confidence interval resamples ten-session blocks 2,000 times. Risk estimates use the previous 252 available index and VIX shocks. The surface study checks selected strikes and maturities for price inconsistencies.</p>'+
    '<h2>Research scope</h2><p>OptionsDX supplies the SPX chain. Cboe and FRED supply volatility, index and rate histories. The ETF chains come from the Philipp D. Dubach dataset. The separate public VIX test evaluates 30-day forecasts in 2024–2025. Spread studies report complete quote pairs on overlapping positions, with no hedge or financing.</p>'+
    (hosted ? link("about","About the project") :
      '<h2>Local reproduction</h2><p>Run <code>.venv/bin/python -B volt/run.py</code> from the project root to reproduce the research. Run <code>.venv/bin/python -B volt/report.py</code> to rebuild this page from the saved results.</p>'+
    '<p><a href="../../docs/METHODOLOGY.md">Full methodology</a> · <a href="../10_verification/configuration.json">Configuration</a> · <a href="../10_verification/manifest.csv">Checksums</a></p></div></section>');
}
function pricing(){
  const quote=db.quote;
  const control=(label,id,value,min,max,step)=>'<label class="lab-field">'+label+'<input type="number" id="'+id+'" value="'+value+'" min="'+min+'" max="'+max+'" step="'+step+'" required></label>';
  $("content").innerHTML=card("European option calculator",
    '<p class="note">Starting values use the '+date(quote.date)+' SPX selection and its implied forward. Black–Scholes–Merton uses spot and Black-76 uses the forward. Rates and volatility are annual percentages.</p>'+
    '<form id="calculator" class="lab-form">'+dropdown("pricingModel","Model",[["spot","Spot"],["future","Forward"]],"future")+
    dropdown("optionSide","Option type",[["1","Call"],["-1","Put"]],"1")+
    control("Spot or forward price","spotPrice",quote.forward.toFixed(2),.01,1000000,.01)+control("Strike","strikePrice",quote.strike,.01,1000000,.01)+
    control("Days to expiry","tenor",quote.days,1,3650,1)+control("Volatility (%)","volatilityInput",(quote.iv*100).toFixed(2),.01,300,.01)+
    control("Rate (%)","interestRate",(quote.rate*100).toFixed(2),-10,100,.01)+control("Dividend yield (%)","divYield",0,-10,100,.01)+
    '</form><div id="valuation"></div>')+
    card("Independent pricing checks",'<p class="note">Synthetic one-year contracts compared with QuantLib. Errors are in price units.</p>'+
    table(["Model","Strike","Type","VOLT","QuantLib","Absolute error"],db.reference.map(r=>[r.model,r.strike,r.side===1?"Call":"Put",num(r.local,6),num(r.reference,6),Math.abs(r.error).toExponential(2)])))+
    card("Path simulation",'<p class="note">Heston Monte Carlo with 40,000 paths. Asian payoffs use the arithmetic average of simulated prices.</p>'+
    table(["Payoff","Steps","Price","Std. error","Analytical price"],db.paths.map(r=>[r.payoff,r.steps,num(r.price,5),num(r.standard_error,5),num(r.reference,5)])))+
    card("Greek validation",table(["Greek","Side","Model","Numerical","Absolute error"],db.greek_checks.map(r=>[r.greek,r.side===1?"Call":"Put",num(r.analytic,6),num(r.numerical,6),Math.abs(r.error).toExponential(2)])));
  const normal=x=>{
    const t=1/(1+.2316419*Math.abs(x));
    const p=Math.exp(-x*x/2)/Math.sqrt(2*Math.PI)*t*(.31938153+t*(-.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));
    return x>=0?1-p:p;
  };
  const calculate=()=>{
    const future=$("pricingModel").value==="future";
    $("divYield").disabled=future;
    if(!$("calculator").checkValidity()){$("valuation").innerHTML='<p class="note">Enter values within the permitted ranges.</p>';return}
    const val=id=>Number($(id).value);
    const s=val("spotPrice"),k=val("strikePrice"),t=val("tenor")/365,r=val("interestRate")/100,
      q=future?r:val("divYield")/100,v=val("volatilityInput")/100,side=val("optionSide");
    const f=s*Math.exp((r-q)*t),discount=Math.exp(-r*t),width=v*Math.sqrt(t);
    const d=Math.log(f/k)/width+width/2;
    const price=discount*side*(f*normal(side*d)-k*normal(side*(d-width)));
    const density=Math.exp(-.5*d*d-q*t)/Math.sqrt(2*Math.PI);
    $("valuation").innerHTML=facts([["Option price",money(price,4)],["Forward",money(f,4)],
      ["Delta",num(side*Math.exp(-q*t)*normal(side*d),5)],["Gamma",num(density/(s*width),5)],
      ["Vega per volatility point",num(density*s*Math.sqrt(t)/100,5)],["Discount factor",num(discount,5)]]);
  };
  $("pricingModel").onchange=()=>{
    $("spotPrice").value=($("pricingModel").value==="future"?quote.forward:quote.spot).toFixed(2);
    calculate();
  };
  $("calculator").oninput=calculate;$("calculator").onsubmit=e=>e.preventDefault();calculate();
}
function experiments(){
  const account=db.portfolio;
  const entries=db.allocation.filter(r=>r.status==="filled");
  const last=account.at(-1);
  const peak=Math.max(...account.map(r=>r.positions));
  $("content").innerHTML=(hosted ? "" : card("Research runs",'<p class="note">The supervisor records each run, model choice and decision on paper trading. The active results reflect the most recent completed run.</p>'+
    table(["Run","Completed (UTC)","Model","Trades","Excess","Sharpe","Paper trading"],[...db.experiments].reverse().map(r=>[r.run,r.utc.slice(0,19).replace("T"," "),r.model,r.trades,pct(r.annual_excess),num(r.sharpe),r.approved?"Eligible":"Blocked"]))))+
    card("Order decisions · SPX",'<p class="note">Entry checks cover contract identity, quote quality, margin and the 2% stress limit. Each order is limited to one straddle.</p>'+
    '<div class="toolbar">'+dropdown("approval","Order decision",[["all","All orders"],["approved","Approved"],["rejected","Rejected"]],"all")+'</div><div id="orders"></div>')+
    card("Multi-position paper account",'<p class="note">Historical replay · SPY, QQQ and IWM · '+date(account[0].date)+' – '+date(last.date)+'. Equal-weight trailing and EWMA signals, pooled cash and a shared risk budget. IWM is unhedged. Ending equity includes cash interest.</p>'+
    facts([["Ending equity",money(last.equity,2)],["Cash benchmark",money(last.cash_benchmark,2)],["P&L vs cash",colored(last.excess,n=>money(n,2))],["Peak positions",peak],["Entries",entries.length],["Sessions",account.length]])+
    plot("bookEquity",["Paper equity","Cash benchmark"])+(hosted ? "" : '<div class="row"><a href="../11_portfolio/ledger.csv" download>Daily ledger</a><a href="../11_portfolio/positions.csv" download>Positions</a><a href="../11_portfolio/fills.csv" download>Fills</a><a href="../11_portfolio/orders.csv" download>Orders</a></div>'))+
    card("Paper order replay",'<p class="note">Historical example with a fixed entry hedge, a five-session holding period and the same pre-trade risk limits.</p>'+
    table(["Date","Side","Call","Put","Hedge units","Cash balance"],db.paper.map(r=>[date(r.date),r.side,money(r.call,2),money(r.put,2),num(r.hedge_units,3),money(r.cash,2)])))+
    card("Execution costs",'<p class="note">The strategy uses quoted bid and ask prices. The sensitivity test doubles trading costs.</p>'+
    table(["Scenario","Trades","Costs","Annual excess","Drawdown"],db.spx.filter(r=>["strategy","double_cost"].includes(r.name)).map(r=>[labels[r.name],r.trades,money(r.fees),pct(r.annual_excess),pct(r.max_drawdown)])));
  const filter=()=>{const choice=$("approval").value;
    const list=db.decisions.filter(r=>choice==="all"||r.approved===(choice==="approved"));
    pager("orders",list,records=>table(["Date","Strike","Side","Margin","Stress loss","Result"],records.map(r=>[date(r.date),num(r.strike,0),r.direction>0?"Long":"Short",money(r.margin),money(r.stress_loss),r.reason])));
  };
  $("approval").onchange=filter;filter();
  chart("bookEquity",account,["equity","cash_benchmark"],n=>"$"+num(n/1000,0)+"k",{labels:["Equity","Cash"],fill:true});
}
function monitor(){
  const days=db.history.filter(r=>r.atm_iv!=null);
  const last=days.at(-1);
  $("content").innerHTML='<section class="card"><div class="row"><h2>SPX market snapshot</h2>'+dropdown("marketDay","Quote date",days.slice().reverse().map(x=>[x.date,date(x.date)]),last.date)+'</div><div id="marketData"></div></section>'+
    card("Historical implied volatility",plot("rankPlot",["ATM implied volatility","252-session high"]))+
    card("Market coverage",table(["Instrument","First session","Last session","Sessions"],Object.entries(db.markets).map(([name,m])=>[name,date(m.ledger[0].date),date(m.ledger.at(-1).date),m.ledger.length])));
  const update=()=>{
    const dt=$("marketDay").value;
    const row=days.find(r=>r.date===dt);
    const terms=db.term.filter(r=>r.QUOTE_DATE===dt);
    const rates=db.sessions.find(s=>s.date===dt);
    $("marketData").innerHTML=facts([["SPX",num(rates.spot)],["VIX",num(rates.vix_close)],["Prior Treasury rate",pct(rates.rate)],["ATM IV",pct(row.atm_iv)],["IV rank",pct(row.iv_rank)],["IV percentile",pct(row.iv_percentile)]])+
      '<h3>Near-forward expiries</h3>'+table(["Expiry","Days","Strike","Forward","Implied volatility"],terms.map(t=>[date(t.EXPIRE_DATE),t.days,num(t.STRIKE,0),num(t.forward),pct(t.atm_iv)]));
  };
  $("marketDay").onchange=update;update();
  chart("rankPlot",days,["atm_iv","trailing_high"],n=>pct(n,1),{labels:["ATM IV","High"]});
}
function about(){
  const s=db.spx[0], m=db.markets.SPX, t=m.trades[0], last=m.ledger.at(-1);
  const steps=[
    ["Where the numbers come from", "OptionsDX supplied 168 monthly files covering 2010–2023. Each row pairs a call and a put at one strike and expiry. VOLT checked 15.6 million rows for duplicate contracts, missing prices and quotes where the bid exceeded the ask. It removed 352 crossed quotes and saved the cleaned data in Parquet, cutting storage from 5.2 GB to 1.23 GB. Cboe supplied VIX, and FRED supplied S&P 500 closes and one-month Treasury rates. ETF histories extended the research into 2025."],
    ["What volatility measures", "Volatility measures how much prices move. It says nothing about which way they will go. An option gives its buyer a right to buy or sell at a fixed price, called the strike. The more movement traders expect, the more they tend to pay for that right. VOLT works backward from the quoted price to estimate the volatility the market has priced in. This is implied volatility."],
    ["How the forecast works", "VOLT compared three ways to estimate future movement. The trailing model looks at the last 21 trading days. EWMA gives recent days more weight. GARCH also accounts for the tendency of large moves to cluster. Testing each model with three trading thresholds produced nine candidates. The 2015–2020 comparison selected the 21-day model with a one-point threshold. The rules were then held fixed for 2021–2023."],
    ["How a trade is chosen", "On the first session each week, VOLT picks a call and a put with the same strike and expiration, about 30 days away. Together they form a straddle. If expected movement exceeds implied volatility by more than one percentage point, VOLT buys the pair. If implied volatility is higher by more than a point, it sells the pair. Smaller differences lead to no trade."],
    ["How the simulation handles risk", "VOLT starts with $1 million and allows one SPX straddle at a time. It waits until the next session to trade, buys at the ask and sells at the bid. It charges $1.50 per leg per side and 0.01% of hedge turnover. A daily hedge aims to reduce sensitivity to market direction. An entry must pass margin checks and a stress test that limits estimated losses to 2% of equity. Positions usually close after five sessions. Missing exit quotes delay the sale or purchase."],
    ["What the pricing models do", "Black–Scholes and Black-76 estimate option values from market inputs. SABR and Heston help explain why implied volatility varies across strikes and expirations. VOLT calibrated these models on 24 quarterly snapshots and checked 1,609 strikes held aside for testing. The pricing lab lets you change inputs and see how the price and its sensitivities respond."],
    ["What the experiments showed", "The SPX account earned "+money(s.interest)+" in interest. Options and hedges together lost "+money(-s.option_pnl-s.hedge_pnl)+" before "+money(s.fees)+" in costs. Cash alone finished "+money(-last.excess)+" ahead. In 2024–2025, VIX gave the lowest forecast error in both high and low volatility periods. The combined SPY, QQQ and IWM portfolio trailed cash by "+money(-db.portfolio.at(-1).excess)+". The trading rules did not establish a reliable advantage after costs."]
  ];
  $("content").innerHTML=`
    <section class="hero"><canvas id="wave" aria-hidden="true"></canvas>
    <div class="hero-copy"><div class="eyebrow">${projectName.replace("&","&amp;")}</div>
    <h2>Can volatility<br>beat cash?</h2>
    <p>VOLT compares the movement traders expect with the movement a model predicts. It then tests whether trading the difference pays after costs.</p>
    <div class="hero-actions"><button data-page="overview" class="primary">Explore results ${icon("arrow")}</button><button id="walk">How it works ${icon("right")}</button></div></div>
    </section>
    <div class="strip">${[["SPX option records","15.6M"],["Research period","2010–2025"],["SPX trades",s.trades],["Annual excess vs cash",pct(s.annual_excess)]].map(([a,b])=>'<div><span>'+a+'</span><strong>'+b+'</strong></div>').join("")}</div>
    <section class="story" id="story"><div><div class="eyebrow">The research process</div><h2>From prices to trades</h2><p>Follow the data through the models, the trading rules and the final results.</p></div>
    <div class="chapters">${steps.map(([title,body],i)=>'<details '+(i===0?'open':'')+'><summary>'+title+'</summary><p>'+body+'</p></details>').join("")}</div></section>
    <section class="case"><div class="eyebrow">A real example · ${date(t.signal_date)}</div><h2>Why VOLT sold a straddle</h2>
    <p>The market priced in ${pct(t.implied)} volatility. VOLT forecast ${pct(t.forecast)}. The difference exceeded the one-point threshold, so the model sold the pair the next day. By ${date(t.exit)}, the options had become more expensive to buy back. After hedging, costs and financing, the trade lost ${money(-t.pnl,2)} relative to cash.</p>
    <button data-trade="0" class="primary">Inspect this trade ${icon("arrow")}</button></section>
    <section class="story"><div><div class="eyebrow">The verdict</div><h2>What did the account earn?</h2><p>The strategy earned ${pct(s.annual_return)} a year. Cash earned ${pct(db.spx.find(x=>x.name==="cash").annual_return)}. The strategy fell short of the project's requirements for paper trading.</p>${link("performance","Compare strategies")}</div>
    <div class="card">${plot("projectEquity",["SPX strategy","Cash benchmark"])}</div></section>`;
  $("walk").onclick=()=>$("story").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});
  chart("projectEquity",m.ledger,["equity","cash"],x=>"$"+num(x/1000,0)+"k",{labels:["Strategy","Cash"],fill:true});
  const canvas=$("wave"), c=canvas.getContext("2d");
  function draw(){
    const w=canvas.clientWidth,h=canvas.clientHeight,d=devicePixelRatio;
    canvas.width=w*d;canvas.height=h*d;c.scale(d,d);
    const g=c.createLinearGradient(0,0,w,h);
    g.addColorStop(0,"#316052");g.addColorStop(.42,"#79e4bf");g.addColorStop(.72,"#ddff91");g.addColorStop(1,"#419e8b");
    for(let i=0;i<100;i++){
      const z=i/99;
      c.beginPath();
      for(let j=0;j<=300;j++){
        const u=j/300;
        const x=w*(u*1.25-.13+z*.09);
        const crest=Math.exp(-Math.pow((u-.58+.22*z)*5.7,2));
        const y=h*(.57+z*.43-.47*crest*(1-.62*z)+.12*Math.cos(u*10+z*4)+.06*Math.sin(u*17-z*3));
        c.lineTo(x,y);
      }
      c.lineWidth=.85;c.strokeStyle=g;c.globalAlpha=.85-.61*z;c.stroke();
    }
  }
  const observer=new ResizeObserver(draw);observer.observe(canvas);
  chartCleanup.push(()=>observer.disconnect());
}

function render(){
  chartCleanup.forEach(fn=>fn());chartCleanup=[];
  page=location.hash.slice(1);
  if(!Object.hasOwn(sections,page))page="about";
  if($("detail").open)$("detail").close();
  $("title").textContent=sections[page];
  document.title=page==="about" ? projectName : sections[page]+" · "+projectName;
  for(const b of $("nav").querySelectorAll("button")){
    b.classList.toggle("active",b.dataset.page===page);
    if(b.dataset.page===page)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  }
  const m=market(),first=m.ledger[0].date,last=m.ledger.at(-1).date;
  const captions={
    about:projectName,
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
  $("export").hidden=["about","methods"].includes(page)||(page==="pricing"&&!db.reference.length);
  exportPath={overview:ledgerPath(),trades:tradePath(),performance:symbol==="SPX"?"05_spx/comparison.csv":"08_etf/comparison.csv",volatility:symbol==="SPX"?"03_forecasts/daily_variance.csv":"08_etf/"+symbol+"/daily_signals.csv",risk:"06_risk/entry_risk.csv",files:"10_verification/manifest.csv"}[page];
  $("export").innerHTML=icon("download")+(page==="files"?"Export inventory":"Export CSV");
  if(hosted){
    if(page==="files")exportPath="inventory.csv";
    if(page==="volatility")exportPath="03_forecasts/forecast_scores.csv";
    if(page==="experiments")exportPath="06_risk/order_decisions.csv";
  }
  if(page==="pricing")exportPath="02_models/quantlib_comparison.csv";
  if(page==="monitor")exportPath="03_forecasts/iv_history.csv";
  if(!hosted&&page==="experiments")exportPath="10_verification/experiments.csv";
  ({about,overview,trades,performance,volatility,risk,files,methods,monitor,pricing,experiments})[page]();
}
render();
