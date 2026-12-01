# 本地 Swarm 看板

Swarm HQ 读取当前会话及其子 agent 的进度，展示像素公司、成员、消息和协作关系。进度有两种来源：Codex 本机会话日志（`--source codex`，默认），或任何宿主通过[事件协议](event-protocol.md)上报的事件流（`--source events`）。服务只绑定本机 `127.0.0.1`，会话数据留在本机。Three.js 随技能提供，刷新与动画由本地程序执行。

[启动](#启动) · [数据与交互](#数据与交互) · [验证](#验证)

深入主题：[动态工作空间](hq-office.md) · [环节与成员归属](hq-stages.md)

## 启动

开始协作时启动或复用看板。已有相同聊天和时间范围的服务时直接复用。需要新服务时，从技能实际目录找到 `scripts/swarm_board.py`，针对目标项目启动并保留执行会话。

```sh
python3 <skill-dir>/scripts/swarm_board.py serve --workspace <项目绝对路径> --thread-id <会话ID> --port 0 --runtime-file <项目中间目录>/dashboard-runtime.json
# 非 Codex 宿主：用事件流作为进度来源
python3 <skill-dir>/scripts/swarm_board.py serve --source events --workspace <项目绝对路径> --thread-id <根成员ID> --port 0 --runtime-file <项目中间目录>/dashboard-runtime.json
# 事件来源下读取 ZCode 会话记录的用量：会话内启动会自动绑定，其余情况显式指定
python3 <skill-dir>/scripts/swarm_board.py serve --source events --workspace <项目绝对路径> --thread-id <根成员ID> --zcode-session <ZCode会话ID> --port 0 --runtime-file <项目中间目录>/dashboard-runtime.json
```

服务返回 `url`、`threadId`、`since` 和 `readOnly`。共享板启用时 `readOnly` 为 `false`，原生运行记录始终只读。

- **聊天。** 默认按工作目录选择最近活动的主聊天。目录中有多个聊天时，核对返回的 `threadId`，需要时用 `--thread-id <真实会话ID>` 指定。从当前聊天取得真实 ID，只读取相关聊天。
- **时间范围。** 默认从主聊天最近一次任务开始。用 `--since <ISO时间>` 指定下界。
- **用量来源（事件来源）。** 在 ZCode 会话内启动时自动绑定当前会话，其他情况用 `--zcode-session <ZCode会话ID>` 指定；该会话必须属于本工作区。未绑定时只显示 `usage` 事件，`--usage events` 可关闭读取。用量库暂时读不到时保留绑定并重试，恢复后自动显示。

新服务用 `--port 0` 选择空闲端口。启动命令返回运行记录后，另执行就绪检查。复用已有服务时，对它的运行记录执行同一检查。需要固定时间范围时，把同一个 `--since` 值传给就绪检查。

```sh
python3 <skill-dir>/scripts/swarm_board.py ready --runtime-file <项目中间目录>/dashboard-runtime.json --thread-id <会话ID或根成员ID>
```

`ready` 校验主会话、时间范围、`/api/state?brief=1` 和页面。回执里的 `link` 可直接发到聊天，成员与环节计数可说明此刻显示的进度。`uiVersion` 来自实际页面，校验指定界面版本时加 `--ui-version <版本>`。升级本机技能后，已经运行的服务继续从其启动目录提供页面。复用旧服务时，在交付链接时说明其界面版本。

1. 就绪后先在当前聊天的进度消息发送回执中的 Markdown 链接。正式派发、长时间等待和大批量材料读取随后进行。初次只出现主控时，可说明工作环节将在分工确定后更新。
2. 宿主支持打开浏览器时，在用户可见界面打开一次，例如使用 Codex 的 `open_in_codex`。聊天消息里的链接在打开排队或失败时也可直接访问。
3. 分工确定后在同一个看板声明全部环节，随后按真实派发、交接和结束状态更新。阶段更新由看板刷新，当前聊天的最终回复保留同一入口。

就绪检查失败时把原因告知用户。恢复后用已验证的地址交付。

使用期间保留服务的执行会话。用户要求关闭时，在该会话中发送 Ctrl+C。服务由协作任务按需启动或复用。

## 数据与交互

- **刷新。** 自动增量读取会话 JSONL，约每 1.5 秒检查变化，仅在状态变化时推送快照，序列化结果按版本缓存。暂停跟随只影响滚动，不会停止数据接收。
- **精简状态。** 协调者核对服务、成员和环节时请求 `/api/state?brief=1`：只含成员、环节、总计、`membersFile` 与桥状态，不含最多 500 条消息和关系边。完整快照仅给页面和需要消息明细的场景。
- **进度。** 刷新、SSE 等待和动画由程序执行。常规进度记录在约定的文件里，看板按本节所列数据源生成状态。协调者通过原生完成、阻塞和交接事件推进任务。[按事件等待](../SKILL.md#3-派发与等待)
- **成员状态。** 成员来自真实会话及父子关系。工作、等待、完成和中止等状态来自生命周期记录。完成表示当前轮结束，后续派发可以再次进入工作态。
- **消息。** 展示可见的 assistant 消息与工具动作摘要。加密的跨 agent 正文显示为“正文未向本地看板开放”。
- **关系和回放。** 连线来自真实派发、消息目标及会话父子关系。回放按已记录的事件展示关系。
- **用量。** token 按响应生成时间归入窗口，沿完整父链发现成员并按响应 ID 去重。缓存输入包含在输入内。只有累计快照的成员使用估算值，缺项会在看板提示。事件来源绑定 ZCode 会话后，用量取自 ZCode 本地记录的每次成功模型请求，失败和取消的请求不计：子会话按标题里的任务 ID 对应成员，归属以计划里的 `owner` 为准，协调者自己派生、未对应到成员的子会话计入主控并在 `warnings` 中说明；绑定成员的记录覆盖事件里的估算值。
- **共享板。** 原生记录只读。共享板支持发布消息、保存交接文件和请求提及唤醒。HTTP 接口限于同源共享板提交和受限交接文件读取。审批与停止通过宿主的原生工具处理。

### 成员会话

办公室占据首屏，房间导航位于画布下方。拖动画布可平移。点击子成员的人物、工牌或左侧名单，或用键盘激活姓名按钮，可打开该成员的会话侧栏。按 Escape 关闭。主会话的人物、工牌和名单行展示主控状态。角色头顶最多六个可见字符，子成员详情保留全名、任务、模型与用量。

抽屉按时间从新到旧展示本轮公开对话，包括成员的可见回复、定向派发与交接。Codex 日志中可见的用户输入只进入对应会话。加密正文显示占位，能识别的认证头和密钥赋值在展示时遮盖。工具参数、原始输出和内部推理不进入对话。每个发送会话保留最近 500 条可见记录，单条超过 32,000 字符时界面会标明截取。通过同源 `GET /api/conversation?member=<原生成员ID>` 按需读取。下一页传回响应的 `next` 作为 `before`，默认每页 40 条。

## 验证

修改实现后检查实际 `/api/state`、SSE 更新、成员与图关系。在浏览器中验证筛选、切换视图、查看详情和回放。普通任务可复用已经验证的服务。

### 只读画面审计

复用 `?audit=1&exclude=<本次参与者真实ID,...>`，从 `#officeStage.dataset.liveAudit` 读取累计帧摘要。`rooms`、`deskHandoffCount` 记录动态房间与工位交接；`recruitmentCount/departureCount` 与 `arriving/leaving` 记录本次页面会话的招聘和离场，`#officeStage.dataset.arrivingCount/departingCount` 提供当前进出人数；参与者保留 `room`、实际位置、个人 `target`、`slotKind`。`#officeStage.dataset.rooms` 包含房间归属和边界，`lastDeskHandoff` 包含交接事件、发件人、收件人、房间和工位坐标。旧 meeting/phone/pickup 计数兼容保留为零；旧 `insideBoss/rootOutsideCommandFrames` 名称现对应主控第一格的边界；主控审计同时提供工作/休息目标和当前位置。审计只观察画面。原生接收以目标成员的实际回执为准。
