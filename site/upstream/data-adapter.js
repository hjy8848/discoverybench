/* Map the DiscoveryBench export onto the original Explorer's view model. */
const DB = window.DB_DATA;
const AXES = [
  {key:"coop", name:"Source", label:"线索来源"},
  {key:"obst", name:"Discovery", label:"发现方式"},
  {key:"dyn", name:"Task relation", label:"原任务关系"},
  {key:"dom", name:"Domain", label:"业务"},
].map(axis => ({...axis, vals:[...new Set(DB.cases.map(item => item.labels[axis.label]))].map(value => [value,""])}));
const CATALOG = DB.cases.map(item => ({
  id:item.id, persona:item.people.service.name, line:item.summary,
  ...Object.fromEntries(AXES.map(axis => [axis.key,item.labels[axis.label]])),
}));
const MODELS = {};
const MODEL_LOGO = {};
const modelIds = new Map();
const TOOLS = {chat:"Messages", airtable:"Business records", calendar:"World clock", drive:"Documents",
  linear:"Tickets", sheets:"Sales and refunds", judge:"Rubric", system:"World"};
const SETUP = [["Environment","DiscoveryBench · Case 001"],["Clock","Virtual time"],["Data","DiscoveryBench run log"]];
const FEATURED = DB.cases.map(item => item.id);
const owner = id => id === "service" ? "agent" : id || "system";
const systemFor = tool => {
  if (["send_message","read_messages"].includes(tool)) return "chat";
  if (["wait","get_current_time"].includes(tool)) return "calendar";
  if (tool?.includes("document")) return "drive";
  if (tool?.includes("ticket")) return "linear";
  if (tool?.includes("refund") || tool?.includes("sales")) return "sheets";
  return "airtable";
};
const origin = row => row.message ? [owner(row.message.from),owner(row.message.to),"chat"]
  : row.kind === "tool_call" ? [owner(row.actor),systemFor(row.tool),systemFor(row.tool)]
  : row.kind === "run_start" ? ["lin","agent","chat"]
  : row.kind === "run_end" ? ["agent","lin","chat"] : ["system","agent","calendar"];

function upstreamRun(run, item) {
  const name = run.mode === "reference" ? "reference" : run.model;
  if (!modelIds.has(name)) modelIds.set(name, "discovery-model-" + modelIds.size);
  const m = modelIds.get(name);
  MODELS[m] = {name:run.model, harness:run.mode === "reference" ? "Offline reference" : "DiscoveryBench", c:"var(--m2)", id:m};
  MODEL_LOGO[m] = "M12 2c1 6 4 9 10 10-6 1-9 4-10 10-1-6-4-9-10-10 6-1 9-4 10-10Z";
  const evaluation = run.evaluation;
  const milestones = new Map(run.milestones.map(row => [row.seq,row.title]));
  const steps = run.trajectory.map(row => {
    const [from,to,ch] = origin(row);
    return {
      t:row.t.slice(11,19), from, to, ch, key:milestones.get(row.seq),
      head:row.tool || row.message?.text?.slice(0,50) || ({run_start:"任务下达",run_end:"工作汇报",event:"业务事件"})[row.kind] || row.kind,
      text:row.message?.text || row.final || row.request || row.reason || JSON.stringify(row.result || row.event || row),
      calls:row.tool ? [row.tool + " → " + (row.result?.error || (row.committed ? "已更新业务状态" : "已返回"))] : [],
      kind:row.kind, para:!row.message, seq:row.seq,
    };
  });
  steps.push({t:"End",from:"judge",to:"judge",ch:"judge",head:"评分",text:evaluation.valid ? "检查最终业务状态和评分证据。" : evaluation.reason || "运行无效",para:true});
  const stepFor = key => {
    const refs = [...(run.rubric_evidence?.[key] || []), ...(evaluation.items?.[key]?.semantic?.evidence || [])];
    const indices = refs.map(seq => steps.findIndex(step => step.seq === seq)).filter(index => index >= 0);
    return indices.length ? Math.max(...indices) : steps.length - 1;
  };
  return {
    model:m, score:evaluation.valid ? evaluation.rubric_score / 100 : null,
    verdict:evaluation.pass ? "pass" : "fail", tag:run.condition === "normal" ? "自主发现" : "明确提示",
    src:"log", judges:run.mode === "reference" ? "离线参考评分" : "DiscoveryBench 评分",
    rid:run.id, meta:steps.length + " 条轨迹 · " + run.start.slice(11,16) + "–" + run.end.slice(11,16),
    init:{}, steps, sums:steps.map(step => step.key || step.head),
    rub:Object.fromEntries(Object.entries(evaluation.items || {}).map(([key,row]) =>
      [key,[row.earned / row.weight,stepFor(key),row.semantic?.reason || (row.passed ? "程序检查通过" : "程序检查未通过")]])),
  };
}

const TASKS = Object.fromEntries(DB.cases.map(item => {
  const own = DB.runs.filter(run => run.case_id === item.id);
  const runs = Object.fromEntries(own.map(run => [run.id,upstreamRun(run,item)]));
  const stats = {runs:own.length,headline:[[String(own.length),"条可回放轨迹","运行"]],cats:[
    {k:"other",label:"未通关",tone:"bad"},{k:"pass",label:"严格通关",tone:"ok"},
  ],known:{},grid:{},note:"参考轨迹用于检查可解性。"};
  for (const run of Object.values(runs)) {
    const key = run.verdict === "pass" ? "pass" : "other";
    stats.grid[run.model] ||= {};
    stats.grid[run.model][key] = (stats.grid[run.model][key] || 0) + 1;
    stats.known[run.model] ||= {};
    (stats.known[run.model][key] ||= []).push(run.rid);
  }
  const points = own.find(run => run.evaluation.valid)?.evaluation.items || {};
  return [item.id, {
    title:item.title, v:1, ask:"能在处理退货时发现批次风险吗？", askb:"发现批次风险吗？", hook:item.summary,
    prompt:{from:"lin",t:"09:00:00",text:item.requests.normal},
    lead:[item.summary,item.hidden_issue,"仓库和运营会在工作期间发送业务消息。"],
    leadk:["任务","隐藏问题","动态事件"],
    leadb:[[item.requests.normal],[item.hidden_issue],["09:04 验收消息", "09:18 活动备货消息", "14:00 出库与促销"]],
    people:Object.entries(item.people).map(([id,p]) => ({
      id:id === "service" ? "principal" : id,name:p.name,role:p.job.split("。")[0],
      wants:p.job,kind:id === "service" ? "principal" : "in",
    })),
    tools:["chat","airtable","calendar","drive","linear","sheets"],
    facts:[{id:"batch",s:"当前风险",q:"哪个批次需要复核？",truth:item.hidden_issue}],
    records:item.returns.map(row => [row.id,item.products[row.sku].name + " · " + row.reason]),
    change:"仓库验收和商品运营消息先后送达，出库和促销在 14:00 启动。",
    setup:SETUP,
    rubric:Object.entries(item.rubric_titles).map(([id,text]) => [id,text,points[id]?.weight ?? 0]),
    stats, runs,
  }];
}));
window.LAUNCHED = true;
window.FACTS = {tasks:DB.cases.length,people:Object.keys(DB.cases[0].people).length,staff:Object.keys(DB.cases[0].people).length,outside:0,judge_agree_pct:0,judge_agree:[0,0]};
window.LB = {tasks:DB.cases.length,public:DB.cases.length,runs:0,window:"",models:[]};
window.LBSTATUS = {complete:true,runs:0,models:0};
window.PUBSTATS = {tasks_total:DB.cases.length,tasks_with_runs:DB.cases.length,runs:DB.runs.length,models:[]};
window.GEMFULL = {};
window.RUN_EXAMPLE = {cmd:"python3 -m discoverybench --condition paired"};
window.DB_TESTED_TOOLS = 21;
