# 固定批次脚本：断点、复核与封存

主会话直派批次的断点登记、独立复核绑定、封存回执与用量统计。准备与规格见[准备与接续](batch-scripts.md)。

[固定批次断点](#固定批次断点) · [独立复核与封存](#独立复核与封存) · [统计用量](#统计用量)

## 固定批次断点

主会话直派的固定批次可在冻结输入后使用 `checkpoint`。

- 记录保存在同一个 `run-dir` 的 `checkpoints/` 下，每条记录绑定冻结指纹、稳定任务 ID、尝试次数和真实直接父节点。
- 主会话从首轮派发起，为同一交付范围沿用同一任务 ID，并在派发简报中标明任务 ID 和尝试次数，便于按原生事实追查。

```sh
python3 <skill-dir>/scripts/swarm_batch.py checkpoint --workspace <project> --run-dir work/<batch> --task-id write-story --attempt 1 --parent-id <root-id> --state intent
python3 <skill-dir>/scripts/swarm_batch.py checkpoint --workspace <project> --run-dir work/<batch> --task-id write-story --attempt 1 --parent-id <root-id> --state dispatched --agent-id <native-agent-id>
python3 <skill-dir>/scripts/swarm_batch.py checkpoint --workspace <project> --run-dir work/<batch> --task-id write-story --attempt 1 --parent-id <root-id> --state settled --evidence candidates/story.md
python3 <skill-dir>/scripts/swarm_batch.py status --workspace <project> --run-dir work/<batch> --brief
```

**每次尝试的流程。**

1. 每个任务从尝试 1 开始。
2. 只有当前调用首次写入 `intent` 并返回 `may_dispatch: true`，才立即使用宿主的原生工具派发。重复写入相同意图只确认已有记录。
3. 派发成功后，用 `dispatched` 写入工具返回的真实 agent ID。
4. 原父节点核对实际交付后，用 `settled` 绑定批次内证据文件的散列。
5. 复核任务在 `intent` 中加 `--binding-id`，使用 `review-input` 生成的当前版本绑定。

**已交稿后的作者返修。** 独立复核者把修改意见写到批次的 `approvals/`。原父节点沿用作者任务 ID，例如第 1 次尝试已结算时，运行 `checkpoint --task-id write-story --attempt 2 --parent-id <原父节点> --state intent --revision-request approvals/revise-1.md`，并传入原批次的 workspace 和 run-dir。工具核对上次结算证据，把旧证据和此次意见按内容散列保存；首次取得 `may_dispatch: true` 后，向回执中 `revision.agent_id` 对应的原作者续派。仍按 `dispatched`、`settled` 登记。对同一尝试重放不会再次授权，同一份意见也不能开启另一轮返修。再次提出修改时保存新一轮的独立意见。

**状态检查。** `status --brief` 只读已登记任务和封存状态，返回证据路径和续跑建议；宿主负责核实原生状态。已开工但缺少断点的旧批次，仍从原生产物、回报和交接记录核对；已登记断点的批次走状态检查接续。

| 显示的下一步 | 处理方式 |
| --- | --- |
| `verify_native` | 只有派发意图。原父节点确认派发成功时补登 `dispatched`，沿用真实 agent ID。确认从未派发，或旧执行已结束且未交付时，写明原生核对证据，用 `cleared --evidence <文件路径>` 结清当次尝试。仍无法确认时保留待核对。 |
| `check_native` | 已知真实 agent ID，先核对该成员状态和产物。正在工作时沿用原等待路径。 |
| `reuse` / `verify_evidence` | 前者表示已结算证据仍匹配。后者需要核对缺失或变化的证据。业务签核沿用独立复核与封存规则。 |
| `review_current` | 已结算复核版本过期。按当前材料重新生成绑定，使用下一次尝试登记复验。 |
| `next_attempt` | 上次尝试已核对并结清。按既有写入所有权规则登记下一次尝试。 |
| `seal_receipt` | 已验证封存完整，交付回执待补。用摘要列出的批准文件重跑 `seal --receipt`。 |

- 原生派发和回执落盘是两步；两步之间中断时，保留原任务和尝试编号，走 `verify_native`。
- 更换主会话仍须按既有冷接续流程核实原执行者停写与唯一接续权。
- 冻结的 spec 或源文件变化时，创建新批次。

## 独立复核与封存

**`check` 只证明机械一致。** 它只返回 `mechanical: pass` 和当前 `binding`（spec、源文件和产物的散列），绝不代表语义通过。独立复核者须自己完整审查真实材料，写完整报告和批准文件，并复制本次准确的 binding，例如：

```json
{"reviewer":"independent-reviewer","verdict":"pass","binding":{"spec_sha256":"<current>","sources":{"inputs/requirements.md":"<current>"},"artifacts":{"candidates/result.md":"<current>"}},"checks":["requirements","consistency"],"evidence":{"path":"approvals/full-review.md","sha256":"<report>"}}
```

**协调者与 `seal`。**

- 协调者须核实复核者的真实身份与独立性，并确认所有既定检查均已覆盖。
- `seal` 对每份传入的批准核对：verdict 为 pass、binding 准确、冻结的检查集合、报告散列，以及 reviewer 不同于所有 author；需多份报告时重复 `--approval`。
- 任何产物变动都使旧批准失效，必须真实独立地完整重读相应范围并做必要回验，不能只改散列重签。源漂移时 `check` 和 `seal` 都会拒绝。
- `seal` 原子写入 `sealed/manifest.json` 与 `sealed/files/`，保存原始输入、当前产物、准备记录、批准和报告的真实字节。相同封存重跑会校验内容并返回 `idempotent: true`，冲突不覆盖。
- 成功退出 0；失败退出 2，输出短的 `ok: false` 与 `error`。完整文件留盘，root 只取状态、版本绑定和路径，不把封存全文读回模型。

**`review-input` 与 `approve`。** 独立读者用 `review-input` 一次取得冻结的检查名、本次 binding_id 和完整材料。

- 每个文件的 UTF-8 文本等于该路径的 head 加同组的 body，保留原本的换行、标题、标点和字词；任何不完全相同的正文分开显示。
- sources 路径相对工作区；artifacts 路径相对 run，去掉第一个分类目录后取原物。
- 二进制源列在 `read_separately`，用对应工具实读。长输出按原物分段补完。
- 同一复核者已经完整审过上一版且能确定影响范围时，运行 `review-input --since-binding <已读版本 ID>`。回执给出修改文件的完整正文、与之声明等价的文件和未变省略项数量。语义上还依赖其他材料时，可多次传入 `--include sources/inputs/requirements.md` 或 `--include artifacts/candidates/related.md` 取回关联原件。首次审阅、换复核者、上下文丢失或关联不明确时，使用普通 `review-input` 取得全量。复验取得的新 binding 始终覆盖全批，逐项完成冻结的检查后重新签核。
- 读者亲写报告后执行下面的命令，逐项列出自己确认通过的检查，再执行 `seal`：

```sh
python3 <skill-dir>/scripts/swarm_batch.py approve --binding-id <ID> --reviewer <role> --report approvals/full-review.md --approval approvals/review.json --passed <check1> <check2>
```

- 所有批次命令都使用相同的 workspace 和 run-dir。已有不同批准时保留证据，并使用新的批准路径。

**缩短收尾。**

1. 复核者先用 `check --save-binding` 取得内容寻址的 binding 文件路径，并针对该版本独立完成原要求的全部实读。
2. 亲写报告和批准时，可直接载入这个 JSON 对象作为 `binding`。
3. 发现问题时，将修订交责任人，重新取 binding 并复验。
4. 所有批准到齐后，在最后一次提交批准的工具操作中执行 `seal --receipt --approval approvals/review.json`（多份批准各传一次）。
5. `closeout.json` 列出冻结检查、封存清单散列、各独立签核及报告、已封存的产物路径。核验失败不产生新回执；已成功封存但回执写入中断时，相同命令会先复核旧封存再补出回执。

最终计量在会话结束后由宿主读取真实日志。

## 统计用量

`usage` 只读显式日志和 `[since, until)` 时间范围，可重复 `--log`，计入 root、所有实际协调层、执行者和复核者。

**汇总规则。**

- 按权威 `token_usage_record` 响应 ID 去重汇总，不累计 total 快照；实际逐响应 usage 优先于明确关联的 `last_token_usage` 兜底。
- 缺少或无效的权威 ID、缺时间、冲突重复都会拒绝，不能把不可靠结果当完整消耗。

**输出字段。** `input`（含缓存）、`cache`、`noncache`、`output`（含 reasoning 子集）、`reasoning`、`total`、`responses`、`reliable`。不把 reasoning 再加到 output，不推断费用或配额。

**覆盖标记。** `coverage` 给每个输入日志标记 `responses`、`no_activity`、`snapshot_only` 或 `partial`。覆盖不全时保留已确认的小计，`reliable` 与 `ok` 为 false，命令退出码为 2。

给用户的简报只列实际数值、统计范围和样本限制。
