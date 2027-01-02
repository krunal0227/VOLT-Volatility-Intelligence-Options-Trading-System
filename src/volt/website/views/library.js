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
    pager("fileList",result,records=>table(["File","Folder",hosted?"Rows":"Size",""],records.map(([path,bytes,sample])=>{
      const pieces=path.split("/"),group=groupNames[Number(path.slice(0,2))-1]||"Guide";
      const name=pieces.pop();
      return ['<div class="file-name">'+esc(name)+'</div><div class="small">'+esc(pieces.join("/"))+'</div>',group,hosted?num(db.counts[path],0):size(bytes),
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
    '<p><a href="../../docs/METHODOLOGY.md">Full methodology</a> · <a href="../10_verification/configuration.json">Configuration</a> · <a href="../10_verification/manifest.csv">Checksums</a></p>')+'</div></section>';
}

function sourceCatalog(){
  const sources = [
    ["OptionsDX","SPX chains · 2010–2023","Contract selection and simulated fills"],
    ["Cboe","VIX and index histories","Volatility benchmarks and risk scenarios"],
    ["FRED","DGS1MO and SP500","Cash accrual and index checks"],
    ["Philipp D. Dubach","SPY, QQQ and IWM · 2024–2025","Cross-market tests"]
  ];
  const inventory = Object.entries(db.markets).map(([market,{ledger,trades}])=>({
    market,first:ledger[0].date,last:ledger.at(-1).date,days:ledger.length,trades:trades.length
  }));
  $("content").innerHTML = card("Source catalog",table(["Provider","Inputs","Research use"],sources))+
    card("Simulation coverage",'<div class="toolbar">'+
      dropdown("dataMarket","Market",[["","All markets"],...inventory.map(r=>[r.market,r.market])],"")+
      '<a class="primary" id="metadata" download="volt-coverage.json">Download metadata</a></div><div id="dataRows"></div>'+
      '<p class="note">Dates cover the simulated account ledger. A day counts one ledger entry. Trades count closed positions. The source histories include earlier observations for model fitting.</p>')+
    card("Explore the records",'<p class="note">Open the trade journal for individual positions or Research files for downloadable reports. The catalog exports summaries only.</p><button class="primary" data-page="files">Research files</button>');
  function update(){
    const selected=$("dataMarket").value;
    const rows=inventory.filter(r=>!selected||selected===r.market);
    $("dataRows").innerHTML=table(["Market","First day","Last day","Days","Trades"],rows.map(r=>[r.market,r.first,r.last,r.days,r.trades]));
    $("metadata").href="data:application/json;charset=utf-8,"+encodeURIComponent(JSON.stringify({sources,coverage:rows},null,2));
  }
  $("dataMarket").onchange=update;
  update();
}
