# 事件协议：宿主无关的进度数据

任何宿主都可以追加一行 JSON 到事件文件，让 Swarm HQ 显示成员、状态、消息和用量。默认文件为 `<项目>/work/swarm/events.jsonl`，只追加、不改写。

[格式](#格式) · [事件类型](#事件类型) · [写入方式](#写入方式) · [自动上报](#自动上报) · [读取规则](#读取规则)

## 格式

每行一个 JSON 对象，必须以换行结尾，编码 UTF-8。公共字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `type` | 字符串 | `member`、`status`、`message`、`usage` 之一 |
| `id` | 字符串 | 成员的稳定 ID；根成员（协调者）的 ID 默认为 `root` |
| `ts` | ISO 时间 | 事件时间；缺省时由看板用读取时间 |

## 事件类型

**`member`**：登记或更新成员。

| 字段 | 说明 |
| --- | --- |
| `parent` | 父成员 ID；根成员无父，其他成员缺省时挂在 `root` 下 |
| `name`、`nickname` | 显示名与昵称 |
| `role` | `coordinator`、`worker`、`verifier` |
| `model`、`effort` | 模型与推理档位，仅作展示 |
| `brief` | 公开简报，最多 500 字 |

**`status`**：`status` 为 `working`、`waiting`、`completed`、`stopped`、`error` 之一；可带 `task`（当前任务一句话，最多 150 字）。

**`message`**：成员发出的消息。`kind` 为 `message`、`assignment`、`result`、`tool`、`status`；`text` 最多 5000 字；`to` 是接收成员 ID 数组，用于画关系线。

**`usage`**：成员的累计用量，字段 `input`、`cached`、`output`、`turns`，均为非负整数。看板按最新值显示。可带 `source`：`provider` 表示来自模型 API 的返回值，看板按权威用量显示；缺省或 `estimate` 表示宿主自己估算，看板会提示用量含估算。在 ZCode 里不必手写：事件来源的看板可以直接读取会话记录的用量，没覆盖到的成员才用这里的事件，见[看板指南](dashboard.md#启动)。

示例：

```json
{"type":"member","id":"root","role":"coordinator","model":"your-model"}
{"type":"member","id":"alice","parent":"root","name":"alice","role":"worker","brief":"实现接口层"}
{"type":"status","id":"alice","status":"working","task":"编写 src/api"}
{"type":"message","id":"alice","to":["root"],"kind":"result","text":"完成，报告见 work/swarm/reports/api.md"}
{"type":"usage","id":"alice","input":1200,"cached":800,"output":300,"turns":2,"source":"provider"}
```

## 写入方式

用 `scripts/swarm_events.py`，自动补时间并校验字段，不需要手写 JSON：

```sh
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> member --id alice --parent root --name alice --role worker
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> status --id alice --status working --task "编写 src/api"
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> message --id alice --to root --kind result --text-file work/swarm/reports/api.md
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> usage --id alice --input 1200 --cached 800 --output 300 --turns 2
```

写事件是机械操作，应合并到成员已有的工具调用里，不要为它单独增加一轮模型调用。`message --text-file` 只放短摘要，完整报告仍写文件并给路径。

## 自动上报

手动调用容易漏，优先让工具替你上报。

**包住一条命令。** `wrap` 在命令前后自动写 `working` 和 `completed`（非零退出码写 `error`），并附一条短结果消息；命令的输出和退出码原样透传，写事件失败不会让命令失败。

```sh
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> wrap --id alice --task "运行测试" -- python -m pytest -q
```

**接到宿主钩子。** 宿主提供“子 agent 开始或结束”“会话结束”之类的钩子时，把下面的命令填进去即可，具体钩子名与配置以宿主文档为准：

```sh
# 子 agent 开始时
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> member --id <member-id> --parent root --name <name> --role worker
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> status --id <member-id> --status working
# 子 agent 结束时
python3 <skill-dir>/scripts/swarm_events.py --workspace <project> status --id <member-id> --status completed
```

没有钩子的宿主，在成员简报里加一句“开始与结束时各运行一次上面的命令”，并把事件写入并入成员已有的工具调用。

## 读取规则

- 看板用 `swarm_board.py serve --source events` 增量读取，行不完整（缺换行）时等待下次读取。
- 无法解析的行、缺少 `id` 或 `type` 的行被忽略，不会中断读取。
- 文件被截断时看板清空成员并从头重读。
- 未登记的发件成员会自动建成根成员的下属，状态消息仍然显示。
- 事件流只用于展示；真实的派发与完成以宿主的原生回执为准，事件不代表目标成员已执行。
