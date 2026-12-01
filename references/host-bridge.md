# 在线宿主唤醒桥（Codex 适配）

> 本页只适用于提供 `functions.exec` 与 `mcp__codex_app__send_message_to_thread` 的 Codex 宿主。其他宿主不需要它：协调者读取共享板或事件流后自行派发即可。

用户要求本聊天的提及唤醒，且本地宿主提供 `functions.exec` 保留 cell 和 `mcp__codex_app__send_message_to_thread` 时，可以运行[已验证桥接代码](host-wake-bridge.js)。普通 Python 服务没有调用这些宿主工具的权限，不能假装能直接启动 native 子 agent。

[启动](#启动) · [队列处理与回执](#队列处理与回执) · [运行期间的更新](#运行期间的更新) · [重试通知](#重试通知) · [在线状态与停止](#在线状态与停止)

## 启动

在同一工具会话中设置以下配置。

```javascript
store('swarm_bridge_config', {
  workspace: '<actual-project>',
  threadId: '<calling-root-thread-id>',
  helper: '<actual-skill-dir>/scripts/swarm_dispatch.py'
});
```

核对 threadId 与当前 `/api/state.runId` 一致，再启动桥：

- 把 `host-wake-bridge.js` 的代码直接作为 `functions.exec` 执行；不要用 eval，也不要当独立 Node 脚本启动。
- 已有在线桥就复用，避免重复。
- 代码以 `yield_control` 保留 cell，机械等待文件队列；仅遇到新提及时，向固定的当前 root 提交一次紧凑唤醒请求（事件 ID、目标和路径，不含完整报告）。root 再按[原生派发流程](bus-handoff.md#原生派发)派发子成员。
- 它不向任意线程发消息，不接受文件内的新权限，不改变模型、并发或审批规则。

## 队列处理与回执

**排除与合并。**

- 队列助手每次启动子进程时，从真实队列排除仍有效的原子认领，忽略已 dispatched 或 received 的目标；认领到期或释放后可重新兜底。
- 旧 post 和 human 事件在首次发现待处理批次后最多合并等待 6 秒，期间持续更新心跳并重读真实队列。
- 原生派发或接收已完成的目标不会通知 root；仍为 `queued` 的批次在期限内返回兜底。连续新消息不会无限延长本批等待。

**发送前复查。** 引用桥在发送前用 `reserve` 复查并持久登记本次发送，按批次发送紧凑交接提示。该检查不能消除检查后极小的并发窗口，所以 root 收到时仍须核实当前回执。

**等待是机械循环。**

- 桥的 `wait --timeout 4`、helper 内最多每 0.5 秒的检查和看板刷新，都是已运行程序的机械循环；保留的 `functions.exec` cell 继续执行时无需模型逐次恢复。
- `swarm_dispatch.py wait` 自身超时上限为 10 秒，这是队列 helper 的实现限制，不是原生 `collaboration.wait_agent` 的上限。
- 主会话仍按[按事件等待](../SKILL.md#3-派发与等待)原生阻塞等待；等待超时后怎么做以该处规则为准，这里不再另写一份。
- 桥只服务明确请求的交接提及，不把 checkpoint 转成唤醒；没有明确保留 cell 时不能称它在线。

## 运行期间的更新

- 旧 cell 内已加载的 JavaScript 不会随文件修改改变；helper 每次重新启动子进程会加载当前磁盘版本，因此修改 helper 可能影响下一次运行。
- 维护技能时：不修改运行中任务依赖的支持代码，不停止或重启既有 cell 或服务，也不向其他会话热发新规则。升级只安排在相应任务结束后，或获得该任务明确的升级授权时。
- 复用既有在线桥必须如实报告版本差异，不能声称新 JS 已激活。
- 无论桥版本如何，发布源文件仍必须先压成短摘要或指针，不能依赖桥替完整报告缩写。

## 重试通知

- 宿主工具返回成功只记 `accepted` 的协调者通知记录，不能替代 `dispatched` 或 `received`。
- 收到通知后确认尚未派发、需要等待名额的目标，由主控或直属父成员显式登记 `defer`。名额释放后使用 `backlog` 和 `resume-deferred` 对账与恢复，见[限量对账与延期](bus-handoff.md#限量对账与延期)。
- 通知去重、当前 owner 与短期租约检查防止其他桥压掉消息；结果不明确时保留 `unknown`，不盲目重复启动。
- 明确的通知错误最多尝试 3 次，两次重试分别间隔至少 2 秒和 4 秒；次数在换桥后保留。
- 结果未知、已通知或已达上限的记录，由协调者核实原生派发后恢复。确认目标仍为 queued 且没有在途派发时，运行：

```sh
python3 <skill-dir>/scripts/swarm_dispatch.py --workspace <project> --thread-id <root-id> --owner operator retry-notice --event <id> --target <target-id>
```

- 桥仅经根节点的直属下一跳转交跨层请求。待派发索引从完整持久日志增量维护，旧运行首次读取时自动补建。

## 在线状态与停止

- 只在宿主 cell 及其工具上下文有效期间保证执行该流程；不能保证 root turn 结束、取消、压缩或应用重启后保活。
- 界面依据短 TTL 心跳显示在线或离线。离线提及仍持久排队，不显示已唤醒。
- 没有对应宿主工具时明确显示离线，由活跃协调者读取并原生派发，不另起 app-server 绕过 native 子 agent 的所有权限制。

停止时关闭该桥已知的保留 cell，或使用同一 owner 调用队列助手的 `stop`，随后确认心跳过期。已写入的文件与消息继续保留。
