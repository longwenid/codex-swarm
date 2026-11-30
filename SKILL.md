---
name: swarm
description: 让任何大模型或 agent 宿主用子 agent 分工并行、共享进度和独立复核。用户调用 swarm、要求 swarm 模式、蜂群协作，或要求打开 swarm 看板时使用。
metadata:
  version: "1.6.0"
---

# Swarm

用宿主提供的子 agent 能力派发、通信和等待，不绑定具体产品或模型。规则中的 `spawn`、`message`、`wait`、`clean-context` 是能力名，各宿主的对应工具见[宿主适配](references/host-adapters.md)。成员共享工作区，遵循宿主的并发、模型、权限和停止约束。宿主没有子 agent 能力时走[单会话模式](references/solo-mode.md)并如实说明限制。只有实际派发后才报告已使用 swarm 协作。

## 1. 启动看板

开始协作时启动或复用当前会话的本机看板，确认 `/api/state?brief=1` 正常（精简状态，不要读完整快照）后打开一次并交付链接。用户只要求打开看板时，做完本节即可。命令与会话核对见[看板指南](references/dashboard.md)；非 Codex 宿主用事件流提供进度，见[事件协议](references/event-protocol.md)。

## 2. 拆分与分工

小任务不拆，主会话直接做。否则首次派发前按[任务拆分指南](references/task-planning.md)完成：澄清目标与验收、按产物切任务、画依赖分波、先声明全部环节、安排独立复核，可用 `scripts/swarm_plan.py init` 生成骨架，并用 `check` 过闸门，再用 `members` 生成 `sharedBoard.membersFile` 内容（见[环节与成员归属](references/hq-stages.md)）。

- **主会话**：目标、分工、依赖、异常决策、最终汇总；只取短回执和必要证据。
- **执行成员**：各自范围内的实现、整合和完整报告；读取范围由计划的 `reads` 声明，派发前切成切片；按依赖与写入范围组成最小团队；重叠写入串行，或隔离后指定整合者。
- **独立复核者**：独立于所审范围的实现与整合；按验收范围和产物版本安排，并发满时分批。

优先续用同职责、上下文相关且可恢复的成员；确有独立性或并行收益时再建新身份，用 `clean-context` 提供干净上下文。成员归属以宿主的任务树为准。详见[生命周期与职责复用](references/lifecycle.md#会话生命周期与职责复用)。

## 3. 派发与等待

1. **父节点派发任务包。** 简报只放目标、可写范围、验收条件、必读材料路径和回报路径，背景与成员约定放在共享任务包里按路径引用，不在每份简报里复述；支持成员档案的宿主按角色选用档案。格式见[任务包](references/task-planning.md#任务包与简报)，档案见[成员档案](references/host-adapters.md#成员档案)。
2. **按角色读取。** 协调者读范围、版本和证据指针；执行者完整读取 `reads` 声明的范围（派发前切成切片），清单外的证据只走有界检索并留痕；复核者完整读取受影响范围，不切片；长材料先看体量再分组读取，相互独立的读取与检索成组发出，版本未变的已读材料复用。
3. **通过宿主事件交付。** 完成回报约五行：状态、产物、实测范围、证据、阻断。常规进度写入已有文件；真实交接、阻塞、范围变化或需决定时才发消息。文件递交与跨成员路由用[共享板](references/bus-handoff.md)。
4. **父节点收齐结果。** 无可推进的工作时用宿主允许的长事件等待，超时无新事件则继续等，续等前不读进度、不核对看板、不更新清单，短轮询不替代长等待；阶段交接前确认未完成节点的订阅与恢复路径。用户要求停止时停止执行并保留产物。

重试以新证据为依据，同一失败反复出现先定位原因；硬预算以用户或宿主给出的额度为准。长材料与多阶段见[长材料与多阶段任务](references/long-tasks.md#长材料与多阶段任务)。

## 4. 复核与交付

1. **对照当前版本复核。** 复核者拿到原始需求、验收标准、当前产物与报告位置，完整审阅并报告范围、版本、问题与结论。
2. **修订后复验。** 缺陷交原责任人修订，原复核者重读受影响范围并重签当前版本；旧批准与失败证据留档。
3. **按证据交付。** 主会话核对当前版本的独立结论、证据和未决项；未完成则保持待验收。散列只证明机械一致，业务结论以实际复核为准。

## 5. 按需阅读

只在遇到对应场景时打开，不预先通读。

| 场景 | 文件 |
| --- | --- |
| 接入一个新的宿主或模型、安装 ZCode 成员档案 | [宿主适配](references/host-adapters.md) · [成员档案](references/host-adapters.md#成员档案) |
| 声明读取范围、切片与清单外检索 | [读取范围与切片](references/task-planning.md#读取范围与切片) |
| 非 Codex 宿主上报进度 | [事件协议](references/event-protocol.md) |
| 宿主没有子 agent 能力 | [单会话模式](references/solo-mode.md) |
| 选用哪种交接方式 | [交接决策表](references/shared-board.md#选哪种交接方式) |
| 文件递交、提及、投递状态 | [共享板交接](references/bus-handoff.md) |
| 工具变更、验收范围 | [生命周期与验收](references/lifecycle.md#验收范围与工具变更) |
| 批次闭合后续用或换主会话 | [自然批次](references/natural-batches.md) |
| 冻结输入、封存、`context-route` | [批次脚本](references/batch-scripts.md) · [断点与封存](references/batch-review.md) |
| 嵌套负责人换批、用户暂停后接续 | [嵌套接续](references/nested-handoff.md) |
| 统计用量或消耗实验 | [统计用量](references/batch-review.md#统计用量) · [用量评估边界](references/natural-batches.md#用量评估边界) |
| 提及自动唤醒（仅 Codex） | [宿主唤醒桥](references/host-bridge.md) |
| 房间、工位、招聘解雇画面 | [动态工作空间](references/hq-office.md) |
