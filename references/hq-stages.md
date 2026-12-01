# 环节与成员归属

协调者如何声明环节、分配成员，以及原生成员通信。拆分方法见[任务拆分指南](task-planning.md)，房间画面见[动态工作空间](hq-office.md)。

## 环节与成员归属

协调者先按[任务拆分指南](task-planning.md)完成拆分并声明全部环节，再在 `/api/state` 返回的 `sharedBoard.membersFile` 写入公开工作环节与成员归属。每个根聊天使用自己的配置路径。已有 `work/swarm/dashboard-members.json` 按 `threadId` 兼容读取并保存到对应聊天，新配置优先。顶层 `threadId` 必须匹配正在监控的聊天。`stages` 是有序数组，每项有稳定 `id`、`title`、真实成员路径或会话 ID 数组 `members`。每次确定分工或派发后批量更新，服务自动重新加载，无须重启。

```json
{
  "threadId": "<当前真实主聊天ID>",
  "stages": [
    {"id": "design", "title": "方案设计", "members": ["/root/designer"]},
    {"id": "build", "title": "功能实现", "members": ["/root/author", "/root/reviewer"]},
    {"id": "delivery", "title": "交付整理", "members": []}
  ],
  "members": {
    "/root/author": {"roleLabel": "接口实现", "brief": "实现公开分工简报"},
    "/root/reviewer": {"roleLabel": "回归复核", "brief": "独立检查实现与回归范围", "stageId": "build"}
  }
}
```

`members` 简报兼容旧的字符串格式，最多 500 字符；对象格式可同时指定 `brief` 与 `stageId`，有效的显式 `stageId` 优先于环节成员数组。成员不因角色、状态或加密任务正文自动推断归属；没有有效归属时进入唯一的“待分配环节”房间。主控始终属于第一格。删除环节后仍在运行但未重新分配的成员也进入待分配环节，避免成员丢失。

对象里的可选 `roleLabel` 是一行公开职责名，最多 40 字符。用具体对象加动作，并尽量控制在 10 字以内，便于在工牌上完整展示。旧配置缺少该字段时，页面优先显示宿主任务名，缺少任务名时再用宿主昵称或成员 ID。工牌、成员列表、消息和提及选择器共享命名规则。提及选择器仍按真实成员 ID 投递，同名时附上成员路径或 ID 以区分。交接时把职责名写入新负责人的成员记录，可以热更新。

服务 `/api/state` 提供 `stages: [{id,title,memberIds}]`，子成员包含 `stageId`、`stageTitle` 及已配置的 `roleLabel`。房间仅承载真实成员；环节配置不创建 agent，也不会唤醒成员。

上述配置更新用于当前任务已授权的分工变化。维护技能或验证等待策略时，不修改正在执行任务的 `dashboard-members.json`、运行配置或服务，不重启已有服务；隔离验证使用独立目录与明确的测试身份。

## 原生成员通信

当前工具支持成员直接通信；使用 [共享板与原生派发](bus-handoff.md) 保存文件交接与提及。在线宿主桥把提及交给当前 root，再用 `followup_task` 原生启动目标。桥不在线时保留队列，不伪称后台已唤醒。

共享板的消息和交接文件属于可写数据，独立于只读会话监控。提及是否自动派发，以共享板显示的宿主桥在线状态及真实回执为准；桥不能保证跨应用重启保活。
