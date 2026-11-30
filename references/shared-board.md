# 共享板与协作参考索引

默认使用 Codex 原生工具派发，并通过原生完成回报交付。需要传递文件包、跨成员路由或共享记录时，再使用共享板。共享板与只读会话日志分别保存；加密的原生消息及推理内容保持原样，已在途的共享板事件继续按各自状态处理。

任务拆分见[任务拆分指南](task-planning.md)；看板与房间见[看板指南](dashboard.md)。

## 分层目录

| 层 | 文件 | 内容 |
| --- | --- | --- |
| 交接 | [bus-handoff.md](bus-handoff.md) | 发布与读取交接文件、投递状态、原生派发、认领与释放 |
| 协作约定 | [long-tasks.md](long-tasks.md) | 长材料、多阶段任务、低上下文交接与短报 |
| 协作约定 | [lifecycle.md](lifecycle.md) | 成员复用、职责闭合、复核覆盖、验收范围与工具变更 |
| 批次工具 | [batch-scripts.md](batch-scripts.md) | `swarm_batch.py` 的冻结准备、规格、`context-route` |
| 批次工具 | [batch-review.md](batch-review.md) | 断点、独立复核绑定、封存回执、用量统计 |
| 接续 | [natural-batches.md](natural-batches.md) | 自然批次、交接文件与复核、用量评估边界 |
| 接续 | [nested-handoff.md](nested-handoff.md) | 嵌套负责人换批、用户暂停后冷接续 |
| 宿主 | [host-bridge.md](host-bridge.md) | 在线宿主唤醒桥：启动、队列、重试、停止 |

## 投递状态

用 `delivery` 判断交接进展。发布成功只表示文件已写入。

| 状态 | 含义 |
| --- | --- |
| `queued` | 已保存，等待派发。 |
| `dispatched` | 原生派发工具已成功调用。 |
| `received` | 目标成员已阅读并确认。 |
| `error` | 已确认派发或接收失败。 |

读取顺序建议：先读本索引，再按当前需要只打开对应的一份，不一次读完全部参考。
