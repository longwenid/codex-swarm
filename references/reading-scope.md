# 读取范围与原件

协调者按任务分工指定原件，执行者和独立复核者直接读取各自职责所需的完整材料。文件只在负责判断的会话中进入上下文。协调者收路径、版本和结论，相关成员在同一会话中复用版本未变的已读材料。[任务拆分指南](task-planning.md)

## 原件清单

有写入的执行任务在 `reads` 列出必读原件的路径。确实无需读文件时填 `[]`。旧计划中的 `路径#L12` 和 `路径#L12-L40` 作为定位提示。引用前回到原件核对上下文。普通文件在 `swarm_plan.py check` 时校验路径，依赖任务的产物在就绪后生成清单。

父节点从项目目录运行 `python <skill-dir>/scripts/swarm_materials.py materials <plan.json> --task <id>`。回执给出文件数以及 `work/swarm/materials/<任务ID>.sources.json` 的路径。清单的 `sources` 列出原件绝对路径，旧计划的定位提示保存在 `focus`。成员按清单读取原件，包括附录和结尾。长材料需要分页时，沿原件读完全部页。声明 `keywords` 的执行任务还会把首遍检索索引登记在清单的 `evidence` 字段。

## 清单外取证

`python <skill-dir>/scripts/swarm_materials.py extract <plan.json> --task <id> --patterns-file <关键词文件>` 检索 `--files` 指定的源文件或目录，默认依次使用计划的 `sourceRoots` 和本任务的 `reads`。目录内发现受支持的文本文件，其他文本文件可显式列入 `--files`。每次查询在 `work/swarm/materials/<任务ID>.extract-<序号>.json` 登记所有命中的文件与行号。成员按索引读相关原件并引用路径与行号。命中次数和索引路径随调用写入 `<任务ID>.scope.log`，`swarm_plan.py verify` 可汇总。

旧命令的 `--max-hits`、`--max-chars`、`--context` 和 `--allow-large` 可随原命令传入，检索仍生成完整索引。旧计划里的 `read_budget_chars` 也不影响材料交付。

## 角色与接续

- **执行者**按任务验收读取实际需要的原件。范围变化时补充文件路径和用途。
- **复核者**独立确定受影响范围和必要关联，完整核对当前版本的原件、产物及验收条件。
- **协调者**按路径路由材料，按责任收回执、版本和结论。需要了解材料结构时，用 `swarm_materials.py map <文件>` 查看章节位置和体量。

检索索引记录脚本查询的位置，成员判断以对应版本的原件为依据。源文件变更后更新清单或索引，再核对受影响范围。
