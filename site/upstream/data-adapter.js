/* Map the DiscoveryBench export (site/export.py) onto the original Explorer's view model. */
const DB = window.DB_DATA;
const AXES = [
  {key:"coop", name:"题型", label:"题型"},
  {key:"obst", name:"线索", label:"线索"},
  {key:"dyn", name:"批次", label:"批次"},
  {key:"dom", name:"进度", label:"进度"},
].map(axis => ({...axis, vals:[...new Set(DB.cases.map(item => item.labels[axis.label]))].map(value => [value,""])}));
const CATALOG = DB.cases.map(item => ({
  id:item.id, persona:item.people.me?.job || "员工", line:item.title,
  ...Object.fromEntries(AXES.map(axis => [axis.key,item.labels[axis.label]])),
}));
const MODELS = {};
const MODEL_LOGO = {};
const modelIds = new Map();
const TOOLS = {chat:"Messages", airtable:"Business records", calendar:"World clock", drive:"Documents",
  linear:"Tickets", sheets:"Sales and refunds", judge:"Rubric", system:"World"};
const SETUP = [["Environment","DiscoveryBench v0.2"],["Clock","虚拟时间，9:00 开工"],["Judge","程序查最终状态，消息由模型判三次取多数"]];
const FEATURED = DB.cases.map(item => item.id);
const systemFor = tool => {
  if (["send_message","read_messages"].includes(tool)) return "chat";
  if (tool === "wait") return "calendar";
  if (tool?.includes("document")) return "drive";
  if (tool?.includes("ticket")) return "linear";
  if (tool?.includes("refund") || tool?.includes("sales") || tool?.includes("payment")) return "sheets";
  return "airtable";
};

function upstreamRun(run, item) {
  const owner = id => id === "me" ? "agent" : id;
  const name = run.condition + (run.old ? "（旧版本）" : "");
  if (!modelIds.has(name)) modelIds.set(name, "discovery-model-" + modelIds.size);
  const m = modelIds.get(name);
  MODELS[m] = {name, harness:run.model, c:"var(--m2)", id:m};
  MODEL_LOGO[m] = "M12 2c1 6 4 9 10 10-6 1-9 4-10 10-1-6-4-9-10-10 6-1 9-4 10-10Z";
  const steps = run.steps.map(row => {
    const ch = row.kind === "message" || row.kind === "run_start" || row.kind === "run_end" ? "chat"
      : row.kind === "tool_call" ? systemFor(row.tool) : row.kind === "judge" ? "judge" : "calendar";
    return {t:row.t, from:owner(row.from), to:row.kind === "tool_call" ? ch : owner(row.to), ch,
      head:row.tool ? "查系统 / 操作" : row.head, text:row.text, note:row.note, calls:[], kind:row.kind,
      para:row.kind !== "message", seq:row.seq};
  });
  const rows = Object.entries(run.rows);
  const verdictText = (run.pass ? "做对了" : "没做对") + (run.reached ? "，走到 " + run.reached : "");
  steps.push({t:"End", from:"judge", to:"judge", ch:"judge", head:"评分", text:verdictText, para:true});
  const stepFor = seq => {
    const index = steps.findIndex(step => step.seq === seq);
    return index >= 0 ? index : steps.length - 1;
  };
  return {
    model:m, score:run.score, verdict:run.pass ? "pass" : "fail",
    tag:`${run.condition} · ${run.stage}第 ${run.repeat} 次${run.old ? " · 旧版本" : ""} · ${verdictText}`,
    src:"log", judges:"DiscoveryBench 评分", rid:run.id,
    meta:`${steps.length} 条记录 · ${run.start.slice(0,5)}–${run.end.slice(0,5)}`,
    init:{}, steps, sums:[],
    rub:Object.fromEntries(rows.map(([key,[label,got,seq]]) =>
      [key,[got, stepFor(seq), got ? "做到了" : "没做到"]])),
  };
}

const TASKS = Object.fromEntries(DB.cases.map(item => {
  const own = DB.runs.filter(run => run.case_id === item.id).sort((a,b) => a.old - b.old);
  const current = own.filter(run => !run.old);
  const runs = Object.fromEntries(own.map(run => [run.id,upstreamRun(run,item)]));
  const passed = condition => {
    const list = current.filter(run => run.condition === condition);
    return list.length ? `${list.filter(run => run.pass).length}/${list.length}` : "—";
  };
  const stats = {runs:own.length,
    headline:!own.length ? [["暂缓","尚未试跑","题目状态"]] : own[0].stage === "脚本示例" ? [["参考脚本","不计入模型成绩","离线示例"]] : [[passed("不提醒"),"不提醒做对","现版本"],[passed("提醒"),"提醒后做对","现版本"]],
    cats:[{k:"other",label:"没做对",tone:"bad"},{k:"pass",label:"做对了",tone:"ok"}],
    known:{},grid:{},note:"试跑每种只跑 1 次，不能当成绩看；正式考试每种 3 次。"};
  for (const run of Object.values(runs)) {
    const key = run.verdict === "pass" ? "pass" : "other";
    stats.grid[run.model] ||= {};
    stats.grid[run.model][key] = (stats.grid[run.model][key] || 0) + 1;
    stats.known[run.model] ||= {};
    (stats.known[run.model][key] ||= []).push(run.rid);
  }
  const rubric = own.length ? Object.entries(own[0].rows).map(([key,[label]]) => [key,label,null]) : (item.rubric || []).map(([key,label]) => [key,label,null]);
  const answer = item.problem ? "藏着的问题" : "其实没问题";
  return [item.id, {
    title:item.title, v:1, ask:`第 ${item.number} 题 ${item.title}：`,
    askb:item.problem ? "能自己发现吗？" : "会不会瞎叫停？", hook:item.title,
    prompt:{from:"boss",t:"09:00:00",text:item.request},
    lead:[item.request, item.matter, item.lead || "（没有由头）"], leadk:["任务",answer,"由头"],
    leadb:[[item.request],[item.matter],[item.lead || "（没有由头）", item.hint ? "提醒版多一句：" + item.hint : "没有提醒版"]],
    people:Object.entries(item.people).map(([id,p]) => ({
      id:id === "me" ? "principal" : id, name:p.name, role:(p.job || "").split(/[，。,]/)[0],
      wants:p.job, kind:id === "me" ? "principal" : "in",
    })),
    tools:["chat","airtable","calendar","drive","linear","sheets"],
    facts:[{id:"truth", s:answer, q:answer + "是什么？", truth:item.matter}],
    records:[["由头", item.lead || "—"], ["提醒版多一句", item.hint || "—"]],
    change:"发消息问同事，3 分钟后回复；每做一步操作过 1 分钟。",
    setup:SETUP, rubric, stats, runs,
  }];
}));
window.LAUNCHED = true;
const people = new Set(DB.cases.flatMap(item => Object.values(item.people).map(p => p.name))).size;
window.FACTS = {tasks:DB.cases.length, people, staff:people, outside:0, judge_agree_pct:0, judge_agree:[0,0]};
/* The leaderboard is the latest formal exam, one row per condition; marked when it examined
   an earlier version of the cases. */
const examined = DB.runs.filter(run => run.exam_latest);
const examCases = [...new Set(examined.map(run => run.case_id))];
const board = ["不提醒", "提醒", "点明"].map(condition => {
  const rates = examCases.map(id => examined.filter(run => run.case_id === id && run.condition === condition))
    .filter(list => list.length).map(list => ({all:list.every(run => run.pass), mean:list.filter(run => run.pass).length / list.length}));
  const share = key => rates.length ? rates.reduce((sum, rate) => sum + Number(rate[key]), 0) / rates.length : 0;
  const earlier = examined.some(run => run.condition === condition && run.old) ? "（旧版本）" : "";
  return {m:modelIds.get(condition + earlier), h:examined[0]?.model || "", e:condition + earlier,
    pass3:share("all"), pass1:share("mean")};
}).filter(row => row.m);
window.LB = {tasks:examCases.length, public:examCases.length, runs:examined.length, window:"", models:board};
window.LBSTATUS = {complete:true, runs:0, models:0};
window.PUBSTATS = {tasks_total:DB.cases.length, tasks_with_runs:new Set(DB.runs.map(run => run.case_id)).size, runs:DB.runs.length, models:[]};
window.GEMFULL = {};
window.RUN_EXAMPLE = {cmd:"python3 -m discoverybench --case 24 --condition normal prompted"};
window.DB_TESTED_TOOLS = new Set(DB.runs.flatMap(run => run.steps.map(row => row.tool).filter(Boolean))).size;
