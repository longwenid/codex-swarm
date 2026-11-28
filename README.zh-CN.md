# Swarm Factory · 像素工厂

[English](README.md) · 简体中文

**1.1.0 · 2026-11-28**

这是一个**以 Gemini Swarm 为蓝本、面向 Codex 原生多 agent 协作改造的 Skill**。它使用 Codex 自身的子 agent、消息和等待工具，将较大的任务组织成明确分工、文件交接与独立复核，由主会话轻量调度。

这个独立改造版本通过 Codex 原生 agent 执行实际工作，不调用 Gemini 或 Antigravity。**Swarm HQ 像素公司看板**是配套可视化。

## 这个 Skill 能做什么

适合需要明确责任和独立检查的任务：跨模块功能开发、多条线索并行调查、文档编写与审阅，以及多环节交付。

核心是让详细工作留在执行者手里：主会话接收精简进度和证据路径，完整产物与报告直接落盘。简单或依赖紧密的任务不必为了并行而硬拆。

## 怎样协作

1. **主会话负责调度。** 约定目标与验收标准，划分不重叠的文件所有权，安排依赖并原生派发成员；处理异常和用户简报。
2. **执行者负责产物。** 代码、正文、调查、整合与完整报告均由执行者完成。大体量输入只传文件路径，由执行者按需读取，不经主控中转全文。
3. **交接只传短摘要和路径。** 每项任务约五行回报：状态、产物路径、真实验证范围与结果、证据路径、阻断事项。正文、代码、差异和日志留在文件中，共享板只发布摘要与指针。
4. **未参与实现的成员独立复核。** 复核者读取真实产物、执行适当检查；确认问题交作者修复，再检查修订结果。主会话依据复核结论和证据判断是否可交付。

这些是协作约定，不会自动清空已有上下文，也不提供无限并发。实际执行遵循原生工具、权限和可用 agent 名额。完整约定见 [技能说明](SKILL.md)。

## 安装与开始使用

需要 **Python 3.10+**、用于实际协作的 Codex 原生工具，以及供看板读取的本地 Codex 会话记录。服务仅使用 Python 标准库，Three.js 随项目提供；三维画面需要支持 WebGL 的浏览器，克隆仓库需要 Git。

克隆 GitHub 仓库，将包含 `SKILL.md` 的目录链接为技能入口。将 `<owner>/<repo>` 替换为真实仓库的所有者与名称，并修改本地路径；使用未占用的入口，或自行明确更新已有安装：

```sh
git clone 'https://github.com/<owner>/<repo>.git' /path/to/skills/swarm-factory
mkdir -p "$HOME/.agents/skills"
ln -s /path/to/skills/swarm-factory "$HOME/.agents/skills/swarm"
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

**1.1.0 亮点：** 动态环节房间与导航；招聘入职与明确解雇；空房、空工位保留及复用；主控桌位与电视位使用短路线，途中状态变化及时替换路线；明确任务所有权、短交接与双语文档。完整变化见 [版本记录](CHANGELOG.md)。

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

[`SKILL.md`](SKILL.md) 是协作入口；`scripts/` 提供看板与交接工具，`assets/` 保存场景和 Three.js，`references/` 提供详细指南，`tests/` 保存检查。版本元数据位于 `VERSION`、`RELEASE.json`；本地 `work/`、`outputs/`、`archive/` 数据不进入公开源码。

在仓库根目录执行核心检查；布局检查还需要 Node.js：

```sh
python3 factory.py --version
python3 factory.py check
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/office-layout.mjs
```

检查覆盖版本元数据、环节归属、在职逻辑、布局、库存及路线几何，不证明原生派发或接收。

可选浏览器检查需要 Playwright 和本地页面服务，环境说明见 [PUBLISHING.md](PUBLISHING.md)。

## 许可与发布

项目许可证尚待仓库所有者确定；发布与许可交接说明见 [PUBLISHING.md](PUBLISHING.md)。

随附 **Three.js 0.187.0**，遵循其 [MIT 许可证](assets/vendor/three/LICENSE)，版本信息见 [version.json](assets/vendor/three/version.json)。
