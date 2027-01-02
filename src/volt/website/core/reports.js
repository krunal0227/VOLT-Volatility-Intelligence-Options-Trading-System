"use strict";
const db = window.research;
const reports = {
  "05_spx/comparison.csv":db.spx, "08_etf/comparison.csv":db.etf,
  "04_validation/comparison.csv":db.validation, "03_forecasts/forecast_scores.csv":db.forecast,
  "03_forecasts/vix_scores.csv":db.vix, "06_risk/entry_risk.csv":db.risk,
  "06_risk/order_decisions.csv":db.decisions, "11_portfolio/ledger.csv":db.portfolio,
  "02_models/quantlib_comparison.csv":db.reference, "03_forecasts/iv_history.csv":db.history,
  "05_spx/spread_studies/comparison.csv":db.spreads, "07_cross_market/dispersion_summary.csv":db.dispersion
};
for(const [name,book] of Object.entries(db.markets)){
  const folder=name==="SPX"?"05_spx":"08_etf/"+name;
  reports[folder+"/trades.csv"]=book.trades.map(({fills,...trade})=>trade);
  reports[folder+"/strategy_ledger.csv"]=book.ledger;
}
const csv=records=>{
  const keys=Object.keys(records[0]);
  const row=values=>values.map(v=>'"'+String(v??"").replaceAll('"','""')+'"').join(",");
  return [row(keys),...records.map(record=>row(keys.map(k=>record[k])))].join("\r\n");
};
db.counts=Object.fromEntries(Object.entries(reports).map(([path,rows])=>[path,rows.length]));
db.files=Object.entries(reports).filter(([,r])=>r.length).map(([path,r])=>{
  const columns=Object.keys(r[0]);
  return [path,null,{columns,data:r.slice(0,5).map(v=>columns.map(k=>v[k]))}];
});
reports["inventory.csv"]=db.files.map(([file])=>({file,rows:db.counts[file]}));
window.downloadReport = function(path){
  const url=URL.createObjectURL(new Blob([csv(reports[path])],{type:"text/csv"}));
  const a=document.createElement("a");a.href=url;a.download=path.split("/").pop();a.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
};
document.addEventListener("click",e=>{
  const a=e.target.closest("a[download]");
  if(a && a.protocol!=="data:"){e.preventDefault();window.downloadReport(a.getAttribute("href").slice(2))}
});
