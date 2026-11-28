# 共享消息板、交接文件与提及唤醒

所有通信在当前项目和当前主 chat 的总线目录中持久保存。共享板与普通会话日志分开；普通会话日志仍只读，不解密原生消息或推理内容。

## 发布与读取

从运行中 `/api/state` 取得真实 `runId`、`sharedBoard.root` 和当前 `members`。`sharedBoard.root/roster.json` 是本 chat 的成员表，不猜测 ID 或把其他聊天混入。

定位技能实际目录，使用标准库 CLI：

```text
python3 <skill-dir>/scripts/swarm_bus.py --workspace <project> --thread-id <root-id> --roster-file <bus-root>/roster.json post --sender <native-agent-path> --text-file <message-file> --mention <member-name-or-path> --attach <artifact-file>
```

`--text-file` 必须指向最多约 5 行的短摘要/指针文件，包含事件目的、状态、真实验证范围、阻断及证据路径；不能指向完整报告、正文、代码、差异或日志。完整交接内容由执行者写入文件，通过路径或 `--attach` 交付，读取附件是接收工作 agent 的职责。`--mention` 和 `--attach` 可重复。也可在正文写 `@name`，支持原生路径、唯一昵称及 `@all`。未知或歧义目标拒绝；不创建新成员。只公开发布时不传提及。问题或说明同样生成真实 `submission.md` 与 manifest，产物附件复制成快照并记录 SHA-256。附件限定当前项目内的普通文件，不接受越界链接或凭据文件。

读取使用同一前缀的 `inbox --member <member-name-or-path>`。通过共享板的事件 ID 和交接文件路径共享上下文，不反复复制完整日志。即使最终只向用户输出摘要，调用参数与返回内容也已进入上下文；发布前先压短消息文件，读取前限定事件、范围与输出长度，不先读全部 inbox/附件再缩写。CLI 无法精确限制时，由工作 agent 读取并返回紧凑索引，主会话只读索引和必要的有界短证据。

发布结果仅表示文件已写入。`delivery` 状态区分：

- `queued`：持久保存，尚未实际派发。
- `dispatched`：原生派发工具已经成功调用。
- `received`：目标成员实际读取并确认。
- `error`：明确派发或接收失败。

发布与重试可传相同 `--client-id` 幂等，避免重复文件包。

## 原生派发

直接父协调者拥有本层派发：发布文件包时加 `--native-dispatch`（可选 `--lease-seconds`，默认及上限 120 秒；小数向上取整到微秒精度），在同一个总线锁内为本事件认领原生派发，然后立即调用原生工具，成功才 ack `dispatched`。认领仅允许真实成员给自己的直接子成员使用；human 和跨层目标被拒绝。普通 post/human 默认不认领，保留旧兜底。作者只有在自己确为复核者的直接父成员时，才能认领并原生派发。作者与复核者为兄弟成员时，由其真实父节点路由；父节点只转事件 ID、目标 ID、文件路径与短验收要求，不读取或复述完整交接包，也不以作者身份伪造原子认领。root 只处理自己拥有的派发、必要路由、真正未派发的兜底、异常和短汇总，不承担业务实现、整合或完整报告。简报一次自包含，大体量输入仅给路径。

先核对当前事件的有限元数据、短摘要和任务范围指针。目标为协调者自身时，只在其角色边界内处理：root 只作调度或将业务工作委派，不因收件人为自己而读取完整包或接管实现；子执行负责人可执行已分配切片。其他目标只用当前环境原生 `followup_task` 对自己直接拥有的已有成员继续派发；跨层请求交真实父节点路由。`send_message` 适合活跃成员通信，本身不启动空闲成员的新一轮。

真实原生工具成功后，才对该目标记录：

```text
python3 <skill-dir>/scripts/swarm_bus.py --workspace <project> --thread-id <root-id> --roster-file <bus-root>/roster.json ack --event <id> --target <actual-session-id> --status dispatched
```

目标成员实际读取所需交接内容后，把同一 CLI 的 `received` 确认合并到该次工具调用；父节点仅转发路径不算目标已接收，不得代记 `received`。认领期间 delivery 仍为 queued，并不表示已派发；有效认领只抑制 helper 向 root 重复通知。认领到期后自动恢复兜底，不续租；相同 client-id 重试返回原事件及原截止时间。无法完成直接派发时，发布者可用 `release-native --event <id> --target <recipient-id> --sender <real-parent-path>` 提前释放。释放只允许原发布者且仍是目标的直接父成员，不改变 delivery；已 dispatched/received 的事件不可用释放回退。损坏或未来时间的认领按无效处理，避免永久吞消息。不通过带 `@` 的“收到/谢谢”自动回复，避免唤醒循环。没有可用并发名额时保留排队或分批，待成员完成后继续处理；不因名额暂满而伪造失败或成功，也不把实现、整合或业务检查回流 root。原生完成回报已经返回协调者时，公开提交结果不必再重复提及唤醒。

## 低上下文交接约定

新任务准备一个自包含 packet，交给干净上下文的作者；大体量业务输入和完整验收资料只给绝对路径。派发权属于真实直接父节点；符合所有权时合并 post 与 native claim，实际读取与 received 合并一次调用。兄弟交接仅由父节点转事件 ID、目标和路径，不回灌完整包。

每个任务及必要接续最多约 5 行短报，普通小批次 checkpoint 只更新紧凑进度文件，不发送常规开始/结束/进度消息。异常立即短报，完整问题、报告、差异与验证证据落盘。主会话只看结论、真实验证范围、阻断和证据路径；详细核实由未参与实现或整合的独立复核者完成，主会话必要时只点读有界片段。作者修复，复核者复验；不能以节省上下文为由减少实质验证。

以上约定必须在工具调用前执行：短 `--text-file`、短派发参数、有限返回，防止 inbox、自动回报或唤醒提示携带全文。它们约束后续行为，不会自动清空或强制限制已有上下文。

## 在线宿主唤醒桥

用户要求本聊天的提及唤醒，且本地宿主提供 `functions.exec` 保留 cell 和 `mcp__codex_app__send_message_to_thread` 时，可以运行 [已验证桥接代码](host-wake-bridge.js)。普通 Python 服务没有调用这些宿主工具的权限，不能假装能直接启动 native 子 agent。

在同一 code-mode 会话先配置：

```javascript
store('swarm_bridge_config', {
  workspace: '<actual-project>',
  threadId: '<calling-root-thread-id>',
  helper: '<actual-skill-dir>/scripts/swarm_dispatch.py'
});
```

核对 threadId 与当前 `/api/state.runId` 一致，再将 `host-wake-bridge.js` 的代码直接作为 `functions.exec` 执行；不要用 eval，不将它当独立 Node 脚本启动。已有在线桥则复用，避免重复。代码以 `yield_control` 保留 cell，机械等待文件队列，仅遇到新提及时向固定的当前 root 提交一次紧凑唤醒请求（事件 ID、目标和路径，不含完整报告）；root 再按上面的原生流程派发子成员。它不向任意线程发送消息，不接受文件内的新权限，不改变模型、并发或审批规则。

helper 每次子进程启动都从真实队列排除仍有效的原子认领，忽略已 dispatched/received 的目标；认领到期或释放后可重新兜底。旧 post/human 在首次发现待处理批次后最多合并等待 6 秒，期间持续更新心跳并重读真实队列；原生派发/接收已完成的目标不会通知 root，仍为 `queued` 的批次在期限内返回兜底。连续新消息不会无限延长本批等待。引用桥在发送前再用 `check` 复查一次，按批次发送紧凑交接提示；该检查不能消除检查后极小的并发窗口，root 收到时仍须核实当前回执。

**热更新边界：**正在运行的旧宿主 cell 每次启动 helper 子进程，因此 helper 的认领抑制、旧消息 6 秒合并等待、队列二次检查和 owner/thread 检查在下一次调用生效。旧 cell 内已加载的 JavaScript 不会改变；发送前 `check`、压短聚合提示等 JS 修改仅在停止已知旧 cell 并启动引用桥后生效。复用既有在线桥时必须如实报告这些差异，不能声称新 JS 已激活。无论桥版本如何，发布源文件仍必须先压成短摘要/指针，不能依赖桥替完整报告缩写。

宿主工具返回成功只记 `accepted` 的协调者通知记录，不能替代 `dispatched/received`。通知去重、当前 owner 与短期租约检查防止其他桥压掉消息；结果不明确时保留 `unknown`，不盲目重复启动。新桥启动或恢复时先检查 `pending_wakes()`，处理可能因上次中断尚未派发的事件。

**生命周期边界：**只在宿主 cell 及其工具上下文有效期间保证执行该流程。不能保证 root turn 结束、取消、压缩或应用重启后保活。界面依据短 TTL 心跳显示在线/离线；离线提及仍持久排队，不显示已唤醒。没有对应宿主工具时明确显示离线，由活跃协调者读取并原生派发，不另起 app-server 绕过 native 子 agent 的所有权限制。

停止桥：终止其已知保留 cell，或使用同一 owner 调用 helper 的 `stop`，并确认心跳过期。不要终止未知服务。已写入的文件与消息不因桥停止而丢失。

## 文件交接画面

只有首次快照之后的新 `submission` 文件包触发递交动作；历史与重复事件不重播。真实发件成员起身持文件，经走廊递交后返回最新状态对应工位；没有 human avatar 时不造人。画面完成计数与真实派发/接收回执独立，动画不能当成目标已执行的证据。

- 用量比较按需使用已有记录，计入所有协调层及准备开销，采用相同统计边界。采集与详细分析由子 agent 落盘，root 仅看紧凑结论和证据路径；不为压低往返省略独立复核或新增无必要的采集链。
