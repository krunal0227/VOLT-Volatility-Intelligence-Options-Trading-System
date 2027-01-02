"use strict";
const hosted = Boolean(window.research);
const db = hosted ? window.research : JSON.parse(document.getElementById("dataset").textContent);
const projectName = document.title;
const fileURL = path => (hosted ? "./" : "../") + path;
const $ = id => document.getElementById(id);
const glyphs = {
  data:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0"/>',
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
const sections = {about:"About the project",overview:"Portfolio overview",data:"Data",performance:"Performance",trades:"Trade journal",risk:"Risk analysis",monitor:"Market monitor",volatility:"Volatility lab",pricing:"Pricing lab",experiments:"Experiments",files:"Research files",methods:"Methodology"};
glyphs.about='<path d="M3 18V6l9-4 9 4v12l-9 4zM3 6l9 4 9-4M12 10v12"/>';
const colors = ["#244bc2","#ba651b","#148873","#cb556d"];
const num = (n,d=2) => n==null || !Number.isFinite(n) ? "—" : n.toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const money = (n,d=0) => n==null ? "—" : (n<0?"−":"")+"$"+num(Math.abs(n),d);
const pct = (n,d=2) => n==null?"—":num(100*n,d)+"%";
const signed = (n,format=money) => n>0?"+"+format(n):format(n);
const tone = n => n>0?"positive":n<0?"negative":"";
const colored = (n,format=money) => '<span class="'+tone(n)+'">'+signed(n,format)+'</span>';
const date = n => new Date(n+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
const esc = v=>String(v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const table = (head,rows,cls="") => '<div class="scroll '+cls+'"><table><thead><tr>'+head.map(h=>"<th>"+h+"</th>").join("")+'</tr></thead><tbody>'+rows.map(r=>"<tr>"+r.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+"</tbody></table></div>";
const card = (title,body) => '<section class="card"><h2>'+title+'</h2>'+(reading[title]?explain(reading[title]):"")+body+'</section>';
const metric = (label,value,hint,cls="") => '<div class="metric"><div class="label">'+label+'</div><div class="value '+cls+'">'+value+'</div><div class="hint">'+hint+'</div></div>';
const link = (section,label) => '<button class="link" data-page="'+section+'">'+label+icon("arrow")+'</button>';
const options = (items,chosen) => items.map(([v,label])=>'<option value="'+esc(v)+'" '+(v===chosen?"selected":"")+'>'+esc(label)+'</option>').join("");
const dropdown = (id,label,items,chosen) => '<label class="control"><select id="'+id+'" aria-label="'+label+'">'+options(items,chosen)+'</select></label>';
const tabs = (id,items,active) => '<div class="seg" id="'+id+'">'+items.map(([v,l])=>'<button data-value="'+v+'" class="'+(v===active?"selected":"")+'" aria-pressed="'+(v===active)+'">'+l+'</button>').join("")+'</div>';
const search = (id,placeholder) => '<label class="field">'+icon("search")+'<input id="'+id+'" type="search" placeholder="'+placeholder+'" aria-label="'+placeholder+'"></label>';
const plot = (id,labels) => explain(explanations[id])+ '<div class="legend">'+labels.map((l,i)=>'<span><i style="--color:'+colors[i]+'" class="'+(i===1?"dash":"")+'"></i>'+l+'</span>').join("")+'</div><div class="plot"><canvas id="'+id+'" tabindex="0" aria-label="Interactive '+labels.join(" and ")+' chart"></canvas><div class="tip" hidden></div></div>';
const groupNames = ["Market data","Models","Forecasts","Validation","SPX","Risk","Cross-market","ETF","Reports","Verification","Paper portfolio"];
const labels = {strategy:"Strategy",cash:"Cash",long:"Always long",short:"Always short",double_cost:"Double costs",delayed:"Delayed entry",alternate_days:"Alternate-day hedge",unhedged:"Unhedged",trailing:"Trailing 21 days",ewma:"EWMA",garch:"GARCH",implied:"Implied",vix:"VIX"};
let symbol="SPX", page="overview", period="All", exportPath="", chartCleanup=[];
const market = ()=>db.markets[symbol];
const summary = ()=>symbol==="SPX"?db.spx[0]:db.etf.find(x=>x.symbol===symbol&&x.variant==="strategy");
const dataset = ()=>symbol==="SPX"?db.spx:db.etf.filter(x=>x.symbol===symbol);
const tradePath = ()=>symbol==="SPX"?"05_spx/trades.csv":"08_etf/"+symbol+"/trades.csv";
const ledgerPath = ()=>symbol==="SPX"?"05_spx/strategy_ledger.csv":"08_etf/"+symbol+"/strategy_ledger.csv";
$("nav").innerHTML=Object.entries(sections).map(([k,v],i)=>(i===0?'<p class="nav-label">Research</p>':k==="monitor"?'<p class="nav-label second">Models & markets</p>':k==="experiments"?'<p class="nav-label second">Project</p>':"")+'<button data-page="'+k+'">'+icon(k)+(k==="overview"?"Overview":v)+'</button>').join("");
$("menu").innerHTML=icon("menu");
$("symbolIcon").innerHTML=icon("market");
$("export").innerHTML=icon("download")+"Export CSV";
$("export").onclick=()=>{const a=document.createElement("a");if(hosted)return window.downloadReport(exportPath);a.href=fileURL(exportPath);a.download=exportPath.split("/").pop();a.click()};
// Keep shared research links on the selected market.
const instrument = new URL(location.href).searchParams.get("instrument");
if (Array.from($("symbol").options).some(option=>option.value===instrument)) {
  symbol=instrument;
  $("symbol").value=symbol;
}
$("symbol").onchange=e=>{
  symbol=e.target.value;
  period="All";
  const url=new URL(location.href);
  url.searchParams.set("instrument",symbol);
  history.replaceState(history.state,"",url);
  render();
};
$("menu").onclick=()=>{document.body.classList.toggle("open");$("menu").setAttribute("aria-expanded",document.body.classList.contains("open"))};
document.addEventListener("click",e=>{
  const action=e.target.closest("[data-page]");
  if(action){if(page===action.dataset.page)window.scrollTo(0,0);location.hash=action.dataset.page;document.body.classList.remove("open");$("menu").setAttribute("aria-expanded","false")}
  else if(!e.target.closest("aside,#menu")){document.body.classList.remove("open");$("menu").setAttribute("aria-expanded","false")}
  const trade=e.target.closest("[data-trade]");
  if(trade) showTrade(Number(trade.dataset.trade),trade.closest(".case,#lesson")?db.markets.SPX:market());
});
window.addEventListener("hashchange",()=>{render();window.scrollTo(0,0)});
