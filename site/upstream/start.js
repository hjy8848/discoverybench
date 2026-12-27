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
  if (new URLSearchParams(location.search).get("suite") === "core") {
    const list = await fetch(new URL("../core.json", import.meta.url));
    if (!list.ok) throw new Error("Core selection unavailable");
    const ids = new Set(await list.json());
    const data = window.DB_DATA;
    data.cases = data.cases.filter(item => ids.has(item.id));
    data.runs = data.runs.filter(run => ids.has(run.case_id));
    if (!ids.size || data.cases.length !== ids.size) throw new Error("Incomplete core selection");
    document.title = "DiscoveryBench · 核心候选题";
    const note = document.createElement("aside");
    note.style.cssText = "padding:10px 4%;background:#183b36;color:white;font:14px/1.6 system-ui";
    note.textContent = `核心候选集 · ${ids.size} 题　回放含历史版本，下载数据为完整题库。　`;
    const all = document.createElement("a");
    all.href = "./#tasks";
    all.style.color = "inherit";
    all.textContent = "查看全部题目 →";
    note.append(all);
    document.querySelector("#app").before(note);
  }
  window.LOOP_URL = source + "media/hero-loop.mp4";
  window.LOOP_POSTER = source + "media/hero-loop.jpg";
  window.FILM_URL = source + "media/film-rewind.mp4";
  window.FILM_POSTER = source + "media/poster-rewind.jpg";
  // DiscoveryBench navigation mark, drawn in the upstream logo slot.
  window.LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M2 2h20v20H2z"/><path fill="white" d="m6 16 10-9 2 2-10 9zM18 5h2v2h-2z"/></svg>';
  if (location.hash === "#cases") history.replaceState(null, "", "#tasks");
  if (location.hash === "#results") history.replaceState(null, "", "#home");
  const previous = location.hash.match(/^#replay\/(run-\d+)/);
  if (previous) history.replaceState(null, "", "#tasks");
  if (location.hash.startsWith("#case/")) history.replaceState(null, "", location.hash.replace("#case/", "#task-"));
  await load("data-adapter.js");
  await load("transcript.js");
  await load("app6.js");
  await load("lb-extras.js");
} catch (error) {
  document.querySelector("#app").textContent = "Unable to load DiscoveryBench. Serve the site directory over HTTP.";
  console.error(error);
}
