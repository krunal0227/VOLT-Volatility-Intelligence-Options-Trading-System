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
    '</form><div id="valuation"></div>'+explain("Delta estimates the price change for a one-point move. Gamma measures how delta changes. Vega shows how much a one-point rise in volatility changes the price. The discount factor converts future payments into today’s value."))+
    (db.reference.length?card("Independent pricing checks",'<p class="note">Synthetic one-year contracts compared with QuantLib. Errors are in price units.</p>'+
    table(["Model","Strike","Type","VOLT","QuantLib","Absolute error"],db.reference.map(r=>[r.model,r.strike,r.side===1?"Call":"Put",num(r.local,6),num(r.reference,6),Math.abs(r.error).toExponential(2)]))):"")+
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
