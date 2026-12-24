const app = document.querySelector("#app");
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = (value = "") => String(value ?? "").replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const time = value => value?.slice(11, 16) || "—";
const percent = value => value == null ? "—" : (value * 100).toFixed(0) + "%";
const condition = run => run.condition === "normal" ? "自主发现" : "明确提示";
const score = run => run.evaluation.rubric_score ?? "—";
const verdict = run => !run.evaluation.valid ? "无效" : run.evaluation.pass ? "Pass" : "Fail";
const href = run => "#replay/" + run.id;
const caseId = item => item.id.replace("case_", "Case ");
const desc = item => item.name;
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
const types = {message:"消息", tool_call:"工具调用", event:"业务事件", run_start:"任务下达", run_end:"最终汇报",
  policy_violation:"违规", simulator_rejection:"同事回复校验", judge_error:"评分错误", malformed_tool_call:"无效调用"};
const systems = {service:"售后专员", lin:"林悦", chen:"陈杰", zhou:"周敏", wang:"王浩", system:"系统"};
const actorOf = row => row.actor || row.message?.from || "system";
const actorName = key => systems[key] || key;
let catalog;
let stopPlayback = () => {};

const footer = () => `<footer class="foot"><strong>DiscoveryBench</strong><span>研究原型</span>
  <a class="sp" href="THIRD_PARTY.md">界面来源与许可证 ↗</a></footer>`;
const tags = item => `<div class="tags tagrow">${Object.values(item.labels).map(value => `<span>${esc(value)}</span>`).join("")}</div>`;
const crumb = (title, parent = "") => `<nav class="crumb" aria-label="当前位置">
  <a href="#home">DiscoveryBench</a><span>/</span>${parent}<span>${esc(title)}</span></nav>`;
const title = (heading, detail = "", action = "") => `<div class="thead"><div><h1>${esc(heading)}</h1>${detail}</div>${action}</div>`;
const chip = (text, kind = "") => `<span class="chip ${kind}">${esc(text)}</span>`;
const initials = name => name.length <= 3 ? name : name.slice(0, 2);
const avatar = key => `<span class="av" data-person="${esc(key)}">${esc(initials(actorName(key)))}</span>`;

function facts(entries, colored = false) {
  return `<div class="${colored ? "facts" : "statrow"}">${entries.map(([value, label]) =>
    `<div class="${colored ? "fact" : ""}"><b>${esc(value)}</b><span>${esc(label)}</span></div>`).join("")}</div>`;
}

function actorPlot(run, preview = false) {
  const start = Date.parse(run.start);
  const span = Math.max(60_000, Date.parse(run.end) - start);
  const ticks = Array.from({length: 6}, (_, index) => {
    const minutes = Math.round(start / 60000 + index / 5 * span / 60000);
    return new Date(minutes * 60000).toTimeString().slice(0, 5);
  });
  const key = new Set(run.milestones.map(mark => mark.seq));
  const lanes = Object.entries(systems).map(([actor, name]) => {
    const marks = run.trajectory.filter(row => actorOf(row) === actor);
    // Separate same-minute activity slightly within its timestamp so it stays selectable.
    const positions = new Map();
    return `<div class="lane"><div class="lane-lab">${avatar(actor)}${esc(name)}</div>
      <div class="track">${marks.map(row => {
        const startPercent = Math.max(0, Math.min(100, (Date.parse(row.t) - start) * 100 / span));
        const overlaps = positions.get(row.t) || 0;
        positions.set(row.t, overlaps + 1);
        const left = Math.min(100, startPercent + overlaps * 0.5).toFixed(2);
        const label = esc(`${time(row.t)} ${types[row.kind] || row.kind} ${row.tool || ""}`);
        return preview
          ? `<i class="mark ${key.has(row.seq) ? "key" : ""}" style="--at:${left}%" title="${label}"></i>`
          : `<button class="mark ${key.has(row.seq) ? "key" : ""}" style="--at:${left}%" data-seq="${row.seq}" aria-label="${label}" title="${label}"></button>`;
      }).join("")}</div></div>`;
  }).join("");
  return `<div class="actor-plot" aria-label="参与者虚拟时间轨迹"><div class="time-axis">
    ${ticks.map(tick => `<span>${tick}</span>`).join("")}</div>${lanes}</div>`;
}

function home() {
  const first = catalog.cases[0];
  const run = catalog.runs.find(row => row.case_id === first.id && row.condition === "normal") || catalog.runs[0];
  const replayLink = run ? `<a class="btn sec" href="${href(run)}">观看回放 <span aria-hidden="true">↗</span></a>` : "";
  app.innerHTML = `<main id="main">
    <section class="hero wrap">
      <div class="hero-copy"><span class="lab">DiscoveryBench Explorer</span>
      <h1>能解决问题。<br><span>也能发现问题吗？</span></h1>
      <p>在一项日常工作里，观察 Agent 如何察觉迹象、协调同事、采取行动，并完成原始任务。</p>
      <div class="cta"><a class="btn pri" href="#cases">探索案例 <span aria-hidden="true">→</span></a>${replayLink}</div></div>
      ${run ? `<div class="frame hero-frame"><div class="top"><span class="lab">虚拟工作时间线</span>${chip(condition(run))}</div>
      ${actorPlot(run, true)}<a class="cap" href="${href(run)}"><p><em>${caseId(first)}</em>${esc(first.title)}</p><span aria-hidden="true">↗</span></a></div>` : ""}
    </section>
    ${facts([[catalog.cases.length, "已实现案例"], [catalog.runs.length, "可回放运行"], [Object.keys(first.people).length, "案例参与者"], [Object.keys(first.rubric_titles).length, "评分维度"]], true)}
    <section class="band wrap"><div class="sechead"><h2 class="h2">从一批普通退货开始。</h2><a class="btn sec sm" href="#cases">查看所有案例 →</a></div>
      <div class="cards">${catalog.cases.map(caseCard).join("")}</div>
    </section>
    <div class="wrap">${footer()}</div></main>`;
}

function caseCard(item) {
  return `<a class="card" href="#case/${esc(item.id)}">
    <div class="case-art"><span class="mono">${caseId(item)}</span><div aria-hidden="true" class="signal-bars"><i></i><i></i><i></i><i></i><i></i></div></div>
    <div class="body"><div class="meta"><h3>${esc(item.title)}</h3><span aria-hidden="true">↗</span></div>
      <p>${esc(item.summary)}</p>${tags(item)}</div></a>`;
}

function cases() {
  const axes = Object.keys(catalog.cases[0].labels);
  app.innerHTML = `<main id="main" class="wrap">${crumb("案例")}
    ${title("探索案例", '<p>按业务、线索来源、发现方式和原任务关系筛选。</p>')}
    <div class="case-filter pane">
      <label><span class="lab">搜索</span><input type="search" id="case-query" placeholder="名称、编号或关键词"></label>
      ${axes.map((axis, index) => `<label><span class="lab">${esc(axis)}</span><select data-axis="${index}">
        <option value="">全部</option>${[...new Set(catalog.cases.map(item => item.labels[axis]))]
          .map(value => `<option>${esc(value)}</option>`).join("")}</select></label>`).join("")}
    </div>
    <p class="lab" id="case-count" aria-live="polite"></p><div class="cards" id="case-cards"></div>${footer()}</main>`;
  const filter = () => {
    const query = $("#case-query").value.trim().toLowerCase();
    const picks = $$("select[data-axis]").map(select => select.value);
    const matches = catalog.cases.filter(item => [item.id, caseId(item), item.title, item.summary, ...Object.values(item.labels)]
      .some(value => value.toLowerCase().includes(query)) && axes.every((axis, index) => !picks[index] || picks[index] === item.labels[axis]));
    $("#case-count").textContent = `${matches.length} / ${catalog.cases.length} 个案例`;
    $("#case-cards").innerHTML = matches.map(caseCard).join("") || '<p>没有符合条件的案例。</p>';
  };
  $(".case-filter").addEventListener("input", filter);
  filter();
}

function runCard(run) {
  return `<a class="runcard ${verdict(run).toLowerCase()}" href="${href(run)}">
    <span class="sc">${esc(score(run))}</span><span><b>${condition(run)} · ${esc(verdict(run))}</b>
    <span>${esc(run.model)} · ${run.trajectory.length} 条记录</span></span><span aria-hidden="true">↗</span></a>`;
}

function casePage(item) {
  const runs = catalog.runs.filter(run => run.case_id === item.id);
  app.innerHTML = `<main id="main" class="wrap">${crumb(caseId(item), '<a href="#cases">案例</a><span>/</span>')}
    ${title(item.title, tags(item), runs.length ? `<a class="btn pri" href="${href(runs[0])}">观看回放 ↗</a>` : "")}
    <div class="tgrid"><div class="col">
      <section class="pane"><h2>任务原文</h2><div class="msg ask"><div class="who">${avatar("lin")}<b>林悦</b><span>售后主管</span></div><p>${esc(item.requests.normal)}</p></div></section>
      <section class="pane"><h2>人物与职责</h2><div class="people">${Object.entries(item.people).map(([key, role]) =>
        `<div class="person">${avatar(key)}<div><b>${esc(desc(role))}</b><p>${esc(role.job)}</p></div></div>`).join("")}</div></section>
      <section class="pane"><details><summary>隐藏问题与初始库存</summary><p>${esc(item.hidden_issue)}</p>
        <div class="table-wrap"><table><thead><tr><th>批次</th><th>商品</th><th>库存</th><th>待发货</th></tr></thead>
          <tbody>${Object.entries(item.inventory).map(([batch, row]) =>
            `<tr><td>${esc(batch)}</td><td>${esc(row.sku)}</td><td>${row.on_hand}</td><td>${row.reserved}</td></tr>`).join("")}</tbody></table></div>
      </details></section>
    </div><div class="col">
      <section class="pane"><h2>可回放运行</h2><div class="runlist">${runs.map(runCard).join("") || "<p>暂无运行。</p>"}</div></section>
      <section class="pane"><h2>初始退货</h2><div class="table-wrap"><table><thead><tr><th>退货单</th><th>商品</th><th>原因</th><th>状态</th><th>金额</th></tr></thead>
        <tbody>${item.returns.map(row => `<tr><td class="mono">${esc(row.id)}</td><td>${esc(item.products[row.sku].name)}</td>
          <td>${esc(row.reason)}</td><td>${row.receipt === "accepted" ? "已验收" : "在途"}</td><td>¥${row.amount}</td></tr>`).join("")}</tbody>
      </table></div></section>
      <section class="pane"><h2>评分标准</h2><div class="rub">${Object.entries(item.rubric_titles).map(([id, name]) =>
        `<div class="rubric-line"><span class="mono">${esc(id)}</span><span>${esc(name)}</span></div>`).join("")}</div></section>
    </div></div>${footer()}</main>`;
}

function labelRow(row) {
  if (row.message) return actorName(row.message.from) + " → " + actorName(row.message.to);
  return row.tool || types[row.kind] || row.kind;
}

function rowSummary(row) {
  if (row.message) return row.message.text;
  if (row.final) return row.final;
  if (row.request) return row.request;
  if (row.reason) return row.reason;
  if (row.result?.error) return row.result.error;
  if (row.event) return ({reply:"同事回复送达", notice:"同事主动消息", dispatch:"计划出库", promotion:"活动开始",
    test_result:"复检结果"})[row.event.type] || row.event.type;
  if (row.committed) return "已更新业务状态";
  return row.tool ? JSON.stringify(row.args) : "";
}

function rubric(run, item) {
  const items = run.evaluation.items || {};
  const references = (key, row) => [...new Set([...(run.rubric_evidence?.[key] || []), ...(row.semantic?.evidence || [])])];
  return `<section class="pane rubric-pane"><h2>Rubric 评分</h2>
    ${Object.keys(items).length ? Object.entries(items).map(([key, row]) =>
      `<div class="rrow ${row.passed ? "st-met" : "st-miss"}"><span class="id">${esc(key)}</span>
        <div><strong>${esc(item.rubric_titles[key])}</strong>
          ${references(key, row).length ? `<div class="evidence">${references(key, row).map(seq =>
            `<button data-jump="${seq}" title="跳到评审证据">#${seq}</button>`).join("")}</div>` : ""}
          ${row.semantic?.reason ? `<p>${esc(row.semantic.reason)}</p>` : ""}</div>
        <span class="bar" aria-hidden="true"><i style="width:${100 * row.earned / row.weight}%"></i></span>
        <span class="w">${row.earned}/${row.weight}</span></div>`).join("") : `<p>${esc(run.evaluation.reason || "暂无评分。")}</p>`}
    ${Object.keys(run.evaluation.penalties || {}).length ? `<p>扣分：${esc(JSON.stringify(run.evaluation.penalties))}</p>` : ""}</section>`;
}

function replay(run, query) {
  const item = catalog.cases.find(row => row.id === run.case_id);
  const other = catalog.runs.filter(row => row.case_id === run.case_id && row.id !== run.id);
  const filteredTypes = [["all","全部"],["message","消息"],["tool_call","工具"],["event","事件"]];
  const rawSeq = query.get("step");
  const starting = run.trajectory.findIndex(row => String(row.seq) === rawSeq);
  let position = Math.max(0, starting);
  let filter = "all";
  let timer;
  app.innerHTML = `<main id="main" class="wrap">${crumb("轨迹回放", `<a href="#cases">案例</a><span>/</span>
    <a href="#case/${esc(item.id)}">${caseId(item)}</a><span>/</span>`)}
    ${title(item.title, `<div class="replay-meta">${chip(condition(run))} ${chip(run.model)} ${chip(verdict(run), run.evaluation.pass ? "ok" : "sand")}</div>`,
    other.length ? `<label class="run-picker"><span class="lab">切换运行</span><select id="run-picker">
      ${[run, ...other].map(row => `<option value="${esc(row.id)}">${condition(row)} · ${esc(row.model)} · ${esc(row.id)}</option>`).join("")}</select></label>` : "")}
    <div class="replay-grid">
      <div class="col">
        <section class="frame plot-frame"><div class="top"><span class="lab">参与者时间线</span><span class="mono" id="play-clock"></span></div>
        ${actorPlot(run)}
        <div class="scrub"><button class="btn pri sm" id="play">播放</button>
          <button class="btn sec sm skip-step" id="prev" aria-label="上一步">←</button>
          <button class="btn sec sm skip-step" id="next" aria-label="下一步">→</button>
          <input id="seek" type="range" min="0" max="${run.trajectory.length - 1}" aria-label="跳到指定步骤" value="${position}">
          <span id="step-count" class="mono"></span></div>
        <div class="milestones">${run.milestones.map(mark => `<button data-jump="${mark.seq}">${esc(mark.title)} <span aria-hidden="true">↗</span></button>`).join("")}</div>
        </section>
        <section class="pane step-detail" id="step-detail"></section>
      </div>
      <section class="frame transcript"><div class="top"><span class="lab">轨迹记录</span></div>
        <div class="filter-row"><div class="seg" role="group" aria-label="筛选轨迹">${filteredTypes.map(([value,label]) =>
          `<button data-type="${value}" aria-pressed="${value === filter}">${label}</button>`).join("")}</div></div>
        <div class="feed-scroll" id="feed-scroll" aria-label="记录列表" tabindex="0"></div>
      </section>
    </div>${rubric(run, item)}${footer()}</main>`;

  function feed() {
    const visible = run.trajectory.filter(row => filter === "all" || row.kind === filter);
    $("#feed-scroll").innerHTML = visible.map(row => `<button class="stp" data-seq="${row.seq}" data-kind="${esc(row.kind)}">
      <span class="hd"><span class="seq mono">#${row.seq}</span><b>${esc(labelRow(row))}</b><time class="mono">${time(row.t)}</time></span>
      <span class="tx">${esc(rowSummary(row))}</span></button>`).join("") || '<p class="no-feed">这个筛选条件暂无记录。</p>';
  }
  function show(scroll = false) {
    const row = run.trajectory[position];
    $("#seek").value = position;
    $("#prev").disabled = position === 0;
    $("#next").disabled = position === run.trajectory.length - 1;
    $("#step-count").textContent = `${position + 1} / ${run.trajectory.length}`;
    $("#play-clock").textContent = time(row.t);
    $$(".mark[data-seq], .stp[data-seq]", app).forEach(node => {
      const active = Number(node.dataset.seq) === row.seq;
      node.classList.toggle("cur", active);
      node.setAttribute("aria-current", active ? "step" : "false");
    });
    $("#step-detail").innerHTML = `<div class="detail-header"><h2>${esc(labelRow(row))}</h2>
      ${chip(types[row.kind] || row.kind)}<time class="mono">${time(row.t)}</time></div>
      <p>${esc(rowSummary(row))}</p><details><summary>查看原始记录 #${row.seq}</summary>
      <pre>${esc(JSON.stringify(row, null, 2))}</pre></details>`;
    if (scroll) {
      const current = $(".stp.cur", app);
      if (current) {
        const box = $("#feed-scroll");
        box.scrollTop += current.getBoundingClientRect().top - box.getBoundingClientRect().top - 12;
      }
    }
  }
  stopPlayback = () => {
    clearInterval(timer);
    timer = undefined;
    const play = $("#play");
    if (play) play.textContent = "播放";
  };
  function select(seq, reveal = false) {
    const target = run.trajectory.findIndex(row => row.seq === Number(seq));
    if (target < 0) return;
    stopPlayback();
    if (reveal && filter !== "all") {
      filter = "all";
      $$("[data-type]", app).forEach(button => button.setAttribute("aria-pressed", button.dataset.type === filter));
      feed();
    }
    position = target;
    show(true);
  }
  feed();
  show(starting >= 0);
  $("#seek").addEventListener("input", event => {
    stopPlayback();
    position = Number(event.target.value);
    show(true);
  });
  $("#play").onclick = () => {
    if (timer) return stopPlayback();
    if (position === run.trajectory.length - 1) position = 0;
    show(true);
    $("#play").textContent = "暂停";
    timer = setInterval(() => {
      position += 1;
      show(true);
      if (position === run.trajectory.length - 1) stopPlayback();
    }, 720);
  };
  $("#prev").onclick = () => select(run.trajectory[position - 1].seq);
  $("#next").onclick = () => select(run.trajectory[position + 1].seq);
  $("#run-picker")?.addEventListener("change", event => { location.hash = "replay/" + event.target.value; });
  $$("[data-type]", app).forEach(button => button.onclick = () => {
    filter = button.dataset.type;
    $$("[data-type]", app).forEach(tab => tab.setAttribute("aria-pressed", tab === button));
    feed();
    show(true);
  });
  $$("[data-jump], [data-seq]", app).forEach(button => {
    if (button.closest("#feed-scroll")) return;
    button.addEventListener("click", () => {
      select(button.dataset.jump ?? button.dataset.seq, true);
      if (button.closest(".rubric-pane")) $(".plot-frame").scrollIntoView({behavior:reduceMotion ? "auto" : "smooth"});
    });
  });
  $("#feed-scroll").onclick = event => {
    const button = event.target.closest("[data-seq]");
    if (button) select(button.dataset.seq);
  };
}

function pairedRuns(runs) {
  const cohorts = new Map();
  for (const run of runs.filter(row => row.evaluation.valid)) {
    const key = JSON.stringify([run.case_id, run.snapshot, run.mode, run.models]);
    if (!cohorts.has(key)) cohorts.set(key, {normal:[],prompted:[]});
    cohorts.get(key)[run.condition].push(run);
  }
  return [...cohorts.values()].flatMap(group => group.normal.slice(0, group.prompted.length)
    .map((left, index) => [left, group.prompted[index]]));
}

function results() {
  const ranked = new Map();
  for (const row of catalog.runs.filter(run => run.condition === "normal" && run.evaluation.valid && run.mode === "llm")) {
    if (!ranked.has(row.model)) ranked.set(row.model, []);
    ranked.get(row.model).push(row.evaluation);
  }
  const average = (rows, key) => rows.reduce((total, row) => total + row[key], 0) / rows.length;
  const order = [...ranked.entries()].sort((a, b) => average(b[1], "pass") - average(a[1], "pass") ||
    average(b[1], "rubric_score") - average(a[1], "rubric_score"));
  const pairs = pairedRuns(catalog.runs);
  app.innerHTML = `<main id="main" class="wrap">${crumb("结果")}${title("实验结果")}
    <div class="result-grid">
      <section class="pane"><h2>模型排行榜</h2>
      ${order.length ? `<p>自主发现组 · 有效模型运行</p><div class="table-wrap"><table><thead><tr><th>模型</th><th>运行</th><th>严格通关率</th><th>平均分</th></tr></thead><tbody>
        ${order.map(([model, rows]) => `<tr><td>${esc(model)}</td><td>${rows.length}</td><td>${percent(average(rows, "pass"))}</td><td>${average(rows, "rubric_score").toFixed(1)}</td></tr>`).join("")}
        </tbody></table></div>` : '<p>暂无真实模型成绩。可以先查看离线参考轨迹和成对运行。</p>'}</section>
      <section class="pane"><h2>Discovery Gap</h2><p>明确提示组与自主发现组的处置率差值，以百分点计。</p>
        ${pairs.length ? pairs.map(([left,right]) => {
          const delta = (right.evaluation.resolution_rate - left.evaluation.resolution_rate) * 100;
          return `<div class="comparison"><div><strong>${delta > 0 ? "+" : ""}${delta} pp</strong><span>${esc(left.model)} · ${left.mode === "reference" ? "离线参考" : "成对运行"}</span></div>
            ${[left,right].map(run => `<a href="${href(run)}">${condition(run)} <b>${percent(run.evaluation.resolution_rate)}</b> ↗</a>`).join("")}</div>`;
        }).join("") : '<p>暂无同一快照上的有效成对运行。</p>'}</section>
    </div>
    <section class="pane result-runs"><h2>全部运行</h2><div class="runlist">${catalog.runs.map(runCard).join("")}</div></section>
    ${footer()}</main>`;
}

function render() {
  stopPlayback();
  const [path, search = ""] = location.hash.slice(1).split("?");
  const [page, id] = path.split("/");
  const nav = page === "case" || page === "replay" ? "cases" : page || "home";
  $$(".nav a").forEach(link => link.setAttribute("aria-current", link.hash === "#" + nav ? "page" : "false"));
  const run = catalog.runs.find(row => row.id === id);
  const item = catalog.cases.find(row => row.id === id);
  if (page === "replay" && run) replay(run, new URLSearchParams(search));
  else if (page === "case" && item) casePage(item);
  else if (page === "cases") cases();
  else if (page === "results") results();
  else home();
  window.scrollTo({top:0, behavior:"instant"});
}

try {
  const response = await fetch("./data-v01.json");
  if (!response.ok) throw new Error("无法加载站点数据");
  catalog = await response.json();
  if (!catalog.cases?.length) throw new Error("案例数据为空");
  addEventListener("hashchange", () => { if (location.hash !== "#main") render(); });
  render();
} catch (error) {
  app.innerHTML = `<main id="main" class="wrap error-state"><h1>无法打开案例浏览器</h1><p>${esc(error.message)}。请通过本地 HTTP 服务打开站点。</p></main>`;
}
