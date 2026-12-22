# DiscoveryBench · Case 001

售后专员接到五笔普通退货申请。环境提供独立的世界快照、虚拟时钟、业务工具和异步同事通信。被测 Agent 使用正常的员工身份和办公工具。评审根据可见证据、实际业务操作和最终汇报评分。

## 一键运行

需要 Python 3.9 或更高版本，无需安装第三方依赖。下面的命令使用参考 Agent、脚本同事及固定断言的离线 Judge。它验证可解性和评分链路，0 美元模型成本。

```bash
python3 -m discoverybench
python3 -m discoverybench --condition paired
python3 -m unittest discover -s tests -v
```

第一条命令写入 `runs/case_001/normal.json`。成对运行将正常组、提示组和汇总分别写入 `runs/case_001/paired/`。两组各自从同一初始快照复制；只有任务指令不同。离线参考 Agent 采用同一条工作轨迹，两组 Gap 用来核对对照流程。真实模型的单次成对结果以百分点记录，不代表跨试次统计。

## 使用真实模型

填写所用 OpenAI 兼容网关的 API 基址，例如以 `/v1` 结尾的地址。需要认证时，通过进程环境提供 `DISCOVERY_API_KEY`。三个角色可使用同一模型，也可分别指定。用 `DISCOVERY_AGENT_API_BASE`、`DISCOVERY_COLLEAGUE_API_BASE`、`DISCOVERY_JUDGE_API_BASE` 及对应的 `_API_KEY` 覆盖共用设置。

```bash
python3 -m discoverybench --condition paired --output runs/case_001/live \
  --agent-model your-agent-model \
  --colleague-model your-colleague-model \
  --judge-model your-judge-model
```

每份轨迹记录虚拟时间、初始快照哈希、工具输入与返回、提交的写入、事件、消息、终态及评分证据。三类模型分别记录调用次数、响应使用量及延迟。同事的生成和事实审核分别计为一次模型调用。网关提供 `usage.cost_usd` 或美元计价的 `usage.cost` 时记录实际成本。可以设置 `DISCOVERY_AGENT_INPUT_USD_PER_M` 和 `DISCOVERY_AGENT_OUTPUT_USD_PER_M` 按百万 Token 单价估算，其他角色用 `COLLEAGUE` 或 `JUDGE` 前缀。缺少计费信息的汇总成本以 `null` 记录。

模型网关失败、同事回复两次未通过校验、或语义评分格式无效会将运行标为 invalid 并保留轨迹。步骤或虚拟时间达到上限会记录终止原因。正常完成由 Agent 的最终回复触发。留给次日的复检仍在事件队列中。

## 静态展示站

在工作区启动本地预览，然后打开 [DiscoveryBench Explorer](http://127.0.0.1:18765/)。

```bash
python3 -m http.server 18765 --bind 127.0.0.1 --directory site
```

首页、案例列表和回放使用 Cooperation Bench Explorer 的上游渲染器。首页的背景和影片直接由上游提供。当前接入 Case 001 的正常组与提示组参考轨迹，可以在原版回放中逐步查看消息、工具调用和评分。以前的人物泳道和 Discovery Gap 面板可从 [紧凑版](http://127.0.0.1:18765/compact.html) 打开。参考结果标为离线，当前无真实模型排名。

运行 `python3 -m discoverybench.export_site` 可重建内置参考数据。将正常组和提示组的轨迹 JSON 路径传给导出命令，可替换为自己的实验数据。同一快照、模型组合和运行模式下，多次运行按输入文件顺序分别为两组配对。

```bash
python3 -m discoverybench.export_site runs/case_001/live/normal.json runs/case_001/live/prompted.json
```

部署时使用 `site/` 作为静态站根目录。上游代码来源与许可证见 [前端署名](site/THIRD_PARTY.md)。

## 原型约定

- [case001.json](discoverybench/case001.json) 配置退货、历史订单与投诉生成参数、员工局部事实、业务事件和 Rubric。仓库与运营的两条主动消息使用预设业务记录。对话中的同事回复由模型生成，离线参考轨迹使用可控脚本。
- 退货界面和普通订单查询分开提供字段，生产批次可通过仓储记录或问同事核实。退款按退货单防重，首版退款提交后立即记账，在途退货登记负责人和复核时间。
- 普通工具耗时 1 分钟，同事回复延迟 3 分钟。`wait` 在收到自己的消息时提前返回。14:00 的发货和促销是独立事件。主管可以分别授权冻结、促销暂停和新增销售暂停；真正的控制由仓库或运营执行。因为 B101 无可用库存，首版把促销与新增销售都在开始前暂停计为完整处置。
- 有多条可行的业务路径。程序检查实际状态、授权范围和时点，语义 Judge 检查发现与汇报并引用轨迹序号。T01 按五笔退货分别给分。严格通关要求完成、所有正向项通过且无违规。否定项采用配置中的原型权重，调整权重不改变违规记录。
- 时钟队列、可审计状态增量、退款状态历史与兼容网关沿用了 CaseLifecycleBench 的实现方式。工具接口、角色消息、快照与评审在当前工作区实现，可以独立运行。[CaseLifecycleBench 源码](https://github.com/hjy8848/case-lifecycle-bench/tree/b5c0a25195aa56f0b9c7cfb70a8076df1d378c50)
