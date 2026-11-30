# Swarm Factory · 像素工厂

[English](README.md) · 简体中文

**1.4.2 · 2026-11-30**

这是一个**以 Gemini Swarm 为蓝本、面向 Codex 原生多 agent 协作改造的 Skill**。它使用 Codex 自身的子 agent、消息和等待工具，将较大的任务组织成明确分工、文件交接与独立复核，由主会话轻量调度。

这个独立改造版本通过 Codex 原生 agent 执行实际工作，不调用 Gemini 或 Antigravity。**Swarm HQ 像素公司看板**是配套可视化。

**1.4.2 稳定版**明确业务产物与辅助工具的职责和验收边界，提前对齐证据格式，按实际影响复验，并结合上下文开销决定成员复用。**本版降耗效果尚未实测。**[发布说明与验证范围](docs/releases/v1.4.2.md)

## 这个 Skill 能做什么

适合需要明确责任和独立检查的任务：跨模块功能开发、多条线索并行调查、文档编写与审阅，以及多环节交付。

核心是让详细工作留在执行者手里：常规进度交给看板与文件，主会话通过短事件和证据路径处理完成、异常、决策与真实交接，按宿主实际限制使用原生阻塞等待，不让模型周期性查进度。完整产物与报告直接落盘。简单或依赖紧密的任务不必为了并行而硬拆。

## 怎样协作

1. **主会话调度最少有效团队。** 根据任务依赖和文件所有权选择执行者，按验收约定与风险安排独立复核，不固定人数、批量、项目领域或模型设置。只有真实依赖或并发管理需要时才增加负责人层。主会话保持轻量调度，可在已有工具调用中合并固定脚本的机械操作；业务实现与详细检查由执行者完成。
2. **计划与交接只包含必要信息。** 在已有紧凑计划中记录必要角色、范围、交付、完成条件及可接受的调用/尝试边界。只有用户或宿主明确提供的额度才作为硬预算，不另建预算表体系。大输入与完整报告留在文件中，交接只传短摘要和路径；可靠原生通信不重复镜像共享板或补回执。
3. **项目标准留在项目内。** 通用规则只约束协作、输入范围、真实所有权、质量门和有界异常处理；语义标准来自当前需求与既有规范，可写入项目约定文件，单项目术语和字段不成为公共必填。全部已约定质量门保留，按实际任务完整检查必要范围。变更使旧 pass 失效，须重读影响范围并做必要复验；机械脚本不能批准业务语义。
4. **依证据和事件继续。** 相同输入或失败没有新证据不重复调用。循环修订或消耗异常增长时，先定位根因、缩小下一步或请求必要决策，不靠加层、增加并行或重复验证延续循环。遵守已约定的尝试边界，不无限重试，如实报告未解决问题。

按交付自然边界与上下文相关性选择 clean context；需要时用自包含 packet 和 `fork_turns="none"` 新身份，不每个微步骤换人、不回读全部历史，也不为省 token 打断活任务。必要修订和复验保留在当前质量闭环。机械脚本可选且不需模型，常规进度交给看板和原生事件等待。本地维护仅用于新运行，不热改运行中的任务或服务。

按用户授权范围，在约定阶段完成后一次读取明确窗口的已有用量日志；持续采集由机械程序承担，模型处理真实完成与必要决策。没有宿主硬限制时，这些执行约束不能保证 token 硬封顶或固定节省额，raw token 不等于费用。实际执行遵循原生工具、权限和可用名额，不会自动清空上下文或提供无限并发。完整约定见 [技能说明](SKILL.md)。

上一批已闭合且新任务已完整落盘时，获授权的新主会话可用 `prepare --dispatch` 一次冻结输入并取得派发信息。旧主会话独有的决策，可在原交付轮次用 `prepare --handoff --brief` 交代。复核者可用 `check --save-binding` 定位所审版本。全部独立批准到齐后，`seal --receipt` 一次完成核验、封存和交付清单，主会话直接引用 `closeout.json`。[批次命令与数据格式](references/shared-board.md#固定批次脚本)

批次闭合且已获准诊断时，宿主可用 `context-route` 取得输入长度、缓存命中和观测时间建议；实际路线还考虑预计往返、冷启动和旧主控交接读取量。独立读者用 `review-input` 获取本轮完整实物和版本绑定，返修后重新完整审读。

## 安装与开始使用

需要 **Python 3.10+**、用于实际协作的 Codex 原生工具，以及供看板读取的本地 Codex 会话记录。服务仅使用 Python 标准库，Three.js 随项目提供；三维画面需要支持 WebGL 的浏览器，克隆仓库需要 Git。

在技能发现目录外克隆仓库。以下命令从发布白名单生成本地快照，并把 `swarm` 入口切换到该快照。更新源码后再次执行安装命令即可。

```sh
git clone 'https://github.com/<owner>/<repo>.git' /path/to/skills/swarm-factory
python3 /path/to/skills/swarm-factory/tools/package_release.py --install-local
```

在 Codex 中使用：

```text
$swarm 实现这个功能，拆分可独立完成的工作，并在交付前独立复核产物。
$swarm 分别调查这些问题，保存报告和支持结论的证据。
$swarm 打开看板。
```

技能名为 `swarm`，不注册内置 `/swarm` 命令。缺少原生子 agent 工具时，单独运行看板无法提供协作能力。

## Swarm HQ：配套协作看板

Swarm HQ 读取选定聊天及其子会话，展示成员、活动、关系和共享消息板。像素公司按实际工作环节生成：主控占两列网格第一格，后续每个环节一间房，执行者和复核者直接到收件人工位递交文件。

**1.4.0 看板时机：** 需求启动后即启动或复用看板服务；确认 `/api/state` 正常即打开一次并交付链接。

**1.2.0 看板更新：** 已声明的空环节默认提供三个实体工位，覆盖首次运行和旧版零席库存；按需扩容，成员离开后保留峰值容量。继续提供 1.1.0 的动态房间、招聘入职、明确解雇和主控短路线。完整变化见 [版本记录](CHANGELOG.md)。

任务完成与解雇不同。离职释放占用，保留历史、房间和桌椅供复用，不会停止原生执行。同一浏览器、同一服务来源可按 `runId`＋`since` 恢复库存；明确删除环节是独立操作。工位身份保持稳定，但前方行扩容可能平移后续行。

以下截图使用**隔离的示意成员与消息**，展示界面效果，不作为原生派发或接收凭证。看板界面目前主要使用中文。

![Swarm HQ 环节房间示意](docs/images/factory-overview.jpg)

![共享消息板与交付状态示意](docs/images/shared-board.jpg)

监控技能项目本身时：

```sh
cd /path/to/skills/swarm-factory
python3 factory.py check
python3 factory.py serve --thread-id 'REAL_ROOT_CHAT_ID' --port 54267
```

默认地址为 [http://127.0.0.1:54267/](http://127.0.0.1:54267/)。`factory.py` 始终以自身目录为工作区；监控其他项目时，直接使用脚本：

```sh
python3 /path/to/skills/swarm-factory/scripts/swarm_board.py serve \
  --workspace /path/to/your/project --thread-id 'REAL_ROOT_CHAT_ID' --port 0 \
  --runtime-file /path/to/your/project/work/swarm/dashboard-runtime.json
```

填入真实主聊天 ID，打开返回的 URL。`--port 0` 选择空闲端口；省略 `--thread-id` 时发现与工作区匹配、最近活动的主聊天，需核对选择。使用 `--since 'ACTUAL_ISO_TIMESTAMP'` 接续明确的时间窗口。保留服务运行会话，关闭时向已知服务发送 Ctrl+C。

- [看板指南](references/dashboard.md)：启动、公开 `dashboard-members.json` 环节与成员配置、房间库存、浏览器缓存、数据范围和画面检查。
- [共享板与宿主桥](references/shared-board.md)：文件交接、提及、原生所有权、派发回执与桥的生命周期。

## 派发与数据边界

**在线 Codex 宿主桥**将提及请求送给当前主控，再由主控原生派发；单独启动 Python 不会获得宿主工具。桥离线时消息继续排队。`queued` 表示已保存，`dispatched` 表示原生派发工具成功，`received` 表示目标实际读取并确认。文件动画或宿主接受协调者通知都不是原生接收凭证。桥不承诺取消、上下文变化或应用重启后持续保活。

看板仅绑定 **127.0.0.1**，使用本地随附资源，不上传会话数据。展示公开元数据、可见消息和主动填写的简报，不暴露隐藏推理，也不解密原生加密消息。会话监控只读；共享板文件是项目 `work/swarm/` 下可写的本地团队数据，布局库存则另存于浏览器。监控与动画不调用模型，实际 agent 工作可能调用模型。看板不替代原生审批或停止工具。

## 项目与检查

[`SKILL.md`](SKILL.md) 是协作入口；`scripts/` 提供看板、交接工具和可选的无模型批次核验，见[固定批次脚本指南](references/shared-board.md#固定批次脚本)。`assets/` 保存场景和 Three.js，`references/` 提供详细指南，`tests/` 保存检查。版本元数据位于 `VERSION`、`RELEASE.json`；本地 `work/`、`outputs/`、`archive/` 数据不进入公开源码。

在仓库根目录执行核心检查；布局检查还需要 Node.js：

```sh
python3 factory.py --version
python3 factory.py check
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/office-layout.mjs
```

检查覆盖发布范围与版本元数据、批次一致性及封存、环节归属、在职逻辑、布局、库存及路线几何，不证明原生派发、接收或业务语义批准。

可选浏览器检查需要 Playwright 和本地页面服务，环境说明见 [PUBLISHING.md](PUBLISHING.md)。

## 许可与发布

项目许可证尚待仓库所有者确定；发布与许可交接说明见 [PUBLISHING.md](PUBLISHING.md)。

随附 **Three.js 0.187.0**，遵循其 [MIT 许可证](assets/vendor/three/LICENSE)，版本信息见 [version.json](assets/vendor/three/version.json)。
