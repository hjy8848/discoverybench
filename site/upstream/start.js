const source = "https://scaleai-cooperation-bench.static.hf.space/";
const load = path => new Promise((resolve, reject) => {
  const script = document.createElement("script");
  script.src = new URL(path, import.meta.url);
  script.onload = resolve;
  script.onerror = reject;
  document.head.append(script);
});
try {
  const response = await fetch(new URL("../data.json", import.meta.url));
  if (!response.ok) throw new Error("DiscoveryBench data is unavailable");
  window.DB_DATA = await response.json();
  window.LOOP_URL = source + "media/hero-loop.mp4";
  window.LOOP_POSTER = source + "media/hero-loop.jpg";
  window.FILM_URL = source + "media/film-rewind.mp4";
  window.FILM_POSTER = source + "media/poster-rewind.jpg";
  // DiscoveryBench navigation mark, drawn in the upstream logo slot.
  window.LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M2 2h20v20H2z"/><path fill="white" d="m6 16 10-9 2 2-10 9zM18 5h2v2h-2z"/></svg>';
  if (location.hash === "#cases") history.replaceState(null, "", "#tasks");
  if (location.hash === "#results") history.replaceState(null, "", "#home");
  const previous = location.hash.match(/^#replay\/(run-\d+)/);
  if (previous) history.replaceState(null, "", "#run-case_001--" + previous[1]);
  if (location.hash.startsWith("#case/")) history.replaceState(null, "", location.hash.replace("#case/", "#task-"));
  await load("data-adapter.js");
  await load("transcript.js");
  await load("app6.js");
  await load("lb-extras.js");
} catch (error) {
  document.querySelector("#app").textContent = "Unable to load DiscoveryBench. Serve the site directory over HTTP.";
  console.error(error);
}
