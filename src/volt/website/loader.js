try {
  const response=await fetch("research.bin");
  if(!response.ok)throw new Error("Data unavailable");
  const stream=response.body.pipeThrough(new DecompressionStream("gzip"));
  window.research=await new Response(stream).json();
  await import("./reports.js");
  await import("./app.js");
} catch(e){
  document.getElementById("content").textContent="Could not load the research. Please refresh the page.";
  console.error(e);
}
