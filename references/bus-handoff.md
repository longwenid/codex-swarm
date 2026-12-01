# 共享板交接与原生派发

默认使用宿主的原生子 agent 工具派发，并通过原生完成回报交付。需要传递文件包、跨成员路由或共享记录时，再使用共享板。已经通过原生通道送达的内容直接使用原回报。

> 本页的工具名（`spawn_agent`、`followup_task`、`wait_agent`、`send_message`、`fork_turns`）是 Codex 的叫法，其他宿主按[宿主适配](host-adapters.md)映射到各自的工具。

[发布与读取](#发布与读取) · [原生派发](#原生派发)

## 发布与读取

从运行中的 `/api/state` 取得真实 `runId`、`sharedBoard.root` 和当前 `members`。从 `sharedBoard.root/roster.json` 核对当前聊天的成员身份。

### 发布交接文件

从技能实际目录运行共享板脚本。

```sh
python3 <skill-dir>/scripts/swarm_bus.py --workspace <project> --thread-id <root-id> --roster-file <bus-root>/roster.json post --sender <native-agent-path> --text-file <message-file> --mention <member-name-or-path> --attach <artifact-file>
```

- **摘要。** `--text-file` 指向约 5 行以内的摘要，包含事件目的、状态、实际验证范围、阻塞和证据路径。
- **附件。** 完整报告、正文、代码、差异和日志由执行者另行保存，通过路径或 `--attach` 交付。接收者读取验收所需的附件。
- **提及。** `--mention` 和 `--attach` 可重复。正文也可以写 `@name`，支持原生路径、唯一昵称及 `@all`。目标须是可明确识别的现有成员。只公开发布时，省略提及参数和正文里的提及。

发布问题或说明同样生成 `submission.md` 和 manifest。附件会复制成快照并记录 SHA-256，须是当前项目内的普通文件，排除越界链接和凭据文件。

### 读取交接与确认状态

读取使用同一前缀的 `inbox --member <member-name-or-path>`，默认返回最近 10 条紧凑索引。`--event <id>` 精确读取，`--limit` 限制条数，`--before <firstCursor>` 读取上一页，`--after <lastCursor>` 读取更新，`--full` 显式展开完整事件。通过共享板的事件 ID 和交接文件路径共享上下文，不反复复制完整日志。即使最终只向用户输出摘要，调用参数与返回内容也已进入上下文；发布前先压短消息文件，读取前限定事件、范围与输出长度，不先读全部 inbox/附件再缩写。主会话可按事件 ID 读取紧凑索引。

发布成功表示文件已写入。用 `delivery` 判断交接进展。

| 状态 | 含义 |
| --- | --- |
| `queued` | 已保存，等待派发。 |
| `dispatched` | 原生派发工具已成功调用。 |
| `received` | 目标成员已阅读并确认。 |
| `error` | 已确认派发或接收失败。 |

同一发布者重试同一份交接时沿用原 `--client-id`。即使发布进程在日志提交后、写回执前中断，重试也会找回原事件、附件快照和当前投递状态。旧任务首次恢复时会从完整日志补建索引。若上次写入留下未换行的尾部，下次发布会先补齐行界，让后续交接正常进入收件箱和派发队列。

## 原生派发

原生派发属于真实直接父节点，默认直接用 spawn/followup 发送自包含的短约定与文件路径，不创建总线事件。

- 执行者与复核者是兄弟成员时由真实父节点路由，不以执行者身份伪造跨层派发或认领；父节点只转目标、文件路径和短验收要求，不读也不复述完整交接包。
- 主会话处理调度、必要路由、真正未派发的兜底、异常和短汇总；固定脚本支持的机械登记与收尾可并入它的工具调用。
- 业务实现、语义整合和完整报告由实际业务责任成员完成。

### 认领与派发回执

确需通过共享板发布文件包并原生派发时，加 `--native-dispatch`（可选 `--lease-seconds`，默认及上限 120 秒；小数向上取整到微秒精度），在同一个总线锁内认领本事件，然后立即调用原生工具，成功才 ack `dispatched`。认领仅允许真实成员给自己的直接子成员使用；human 和跨层目标被拒绝。普通 post/human 默认不认领，保留旧兜底；执行者只有确为复核者的直接父成员时才能认领。

先核对当前事件的有限元数据、短摘要和任务范围指针，再按目标分情况处理：

- **目标是协调者自身。** 主会话按职责调度或运行既有机械工具，业务工作交给实际责任成员，按具体异常读取必要材料。子执行负责人可执行已分配的任务。
- **直接拥有的已有成员。** 当前批次的必要修订用原生 `followup_task` 继续派发。
- **需要新上下文的自然批次。** 由真实父节点用 `spawn_agent(fork_turns="none")` 创建新身份，不能把所有 queued 事件机械转成旧成员的 followup。
- **跨层请求。** 交真实父节点路由。`send_message` 适合活跃成员通信，本身不启动空闲成员的新一轮。

已经创建上述总线派发事件时，真实原生工具成功后才对该目标记录；没有事件的原生派发无需补建事件或回执：

```sh
python3 <skill-dir>/scripts/swarm_bus.py --workspace <project> --thread-id <root-id> --roster-file <bus-root>/roster.json ack --event <id> --target <actual-session-id> --status dispatched
```

目标成员实际读取所需材料后，用同一命令的 `--status received` 自行确认。把纯回执合并到已有工具调用。

### 认领过期与释放

有效认领期间 `delivery` 保持 `queued`，队列助手暂停向主会话发出重复通知。认领到期后自动恢复兜底，不续租；相同 client-id 重试返回原事件及原截止时间。无法完成直接派发时，发布者可用 `release-native --event <id> --target <recipient-id> --sender <real-parent-path>` 提前释放。释放只允许原发布者且仍是目标的直接父成员，不改变 delivery；已 dispatched/received 的事件不可用释放回退。损坏或未来时间的认领按无效处理。

不通过带 `@` 的“收到/谢谢”自动回复，避免唤醒循环。没有可用并发名额时保留排队或分批，待成员完成后继续处理；不因名额暂满而伪造失败或成功，业务实现、语义整合及业务检查继续由相应责任成员完成。原生完成回报已经返回协调者时，不再重复通知。
