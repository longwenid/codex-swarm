# Swarm Factory

English · [简体中文](README.zh-CN.md)

**1.4.2 · 2026-11-30**

A **Codex native multi-agent collaboration skill**, inspired by Gemini Swarm and adapted to Codex's own subagent, messaging and waiting tools. It turns a larger task into clear assignments, file-based handoffs and independent review, with a lightweight main chat coordinating the work.

This independent adaptation runs actual work through Codex native agents, without calling Gemini or Antigravity. **Swarm HQ**, the local pixel office dashboard, is a companion view.

**New in 1.4.2** — separate business deliverables from supporting tool development, align evidence formats before parallel work, scope rechecks to actual impacts, and weigh context costs when reusing members. **Token savings have not yet been measured.** [Release notes and validation scope](docs/releases/v1.4.2.md)

## What it helps with

Use the skill for work that benefits from clear ownership and a second pair of eyes: implementing a feature across separate modules, investigating several independent questions, producing a document with a separate reviewer, or coordinating a multi-step delivery.

The goal is to keep detailed work close to the people doing it. Routine progress stays on the dashboard and in files; the main chat handles completion, exceptions, decisions and real handoffs through concise events and evidence paths. It uses native blocking waits within the host's actual limits, without periodic progress polling by the model. Workers retain full artifacts and reports on disk. Simple or tightly dependent tasks do not need artificial parallelism.

## How the skill works

1. **The main chat coordinates the smallest effective team.** Choose workers from task dependencies and file ownership, and arrange independent review according to acceptance requirements and risk. There is no fixed team size, batch size, project domain or model setting. Add a lead only for real dependency or concurrency needs. The main chat coordinates and can run existing deterministic administration commands in combined tool calls; workers handle business implementation and detailed checks.
2. **Plan and hand off only what is needed.** The existing compact plan records necessary roles, scope, deliverables, completion criteria and acceptable call/attempt boundaries. Only explicit user or host allowances become hard budgets; no separate budget system is required. Large inputs and full reports stay in files; handoffs carry short summaries and paths. Reliable native communication needs no duplicate board post or receipt.
3. **Keep project standards with the project.** Shared rules cover collaboration, input scope, actual ownership, quality gates and bounded exception handling. Semantic criteria come from current requirements and existing project conventions, optionally in a project agreement file. A single project's terms or fields never become universal requirements. Preserve all agreed quality gates and fully check the necessary scope. Changes invalidate prior passes and require rereading the affected scope and necessary rechecks; mechanical scripts cannot grant semantic approval.
4. **Respond to evidence and events.** Do not repeat calls for the same input or failure without new evidence. For repeated revisions or abnormal consumption growth, find the cause, narrow the next step or seek a necessary decision; extra layers, parallel workers and repeated validation do not resolve the loop. Follow agreed attempt limits, avoid endless retries, and report unresolved failures honestly.

Choose clean context at natural delivery boundaries according to context relevance. When needed, use a self-contained packet and a new `fork_turns="none"` identity; do not replace people at every small step, reread the entire history or interrupt active tasks to save tokens. Keep necessary revisions and rechecks within the current quality loop. Mechanical scripts are optional and need no model; the dashboard and native event waits handle routine progress. Local maintenance applies to new runs, without hot updates to active tasks or services.

Within the user-authorized scope, read explicit usage logs once at the agreed completed boundary. Persistent collection can run mechanically, while model activity handles actual completion and necessary decisions. Without a host hard limit, these execution rules cannot guarantee a token cap or fixed savings. Raw token totals do not equal monetary cost. The skill follows native tools, permissions and available slots; it cannot automatically clear context or provide unlimited concurrency. See the complete [skill instructions](SKILL.md).

Once the prior team has finished and the next task is fully specified on disk, an authorized fresh root can run `prepare --dispatch` to freeze inputs and obtain the assignments in one call. A decision held only in the outgoing chat can be recorded during its existing delivery turn with `prepare --handoff --brief`. Reviewers can use `check --save-binding` to reference the exact version they inspect. Once all independent approvals are in place, `seal --receipt` verifies them, seals the batch and writes a single `closeout.json` delivery ledger. [Batch commands and formats](references/shared-board.md#固定批次脚本)

At a closed batch boundary the host can run `context-route` before spending another model turn. Its recommendation informs a host decision that also considers expected model round trips, cold-start input and handoff work. Independent readers use `review-input` for a complete, version-bound read on every review.

## Install and start

You need **Python 3.10+**, Codex native collaboration tools for actual agent work, and local Codex session records for the dashboard. The service uses Python's standard library and bundles Three.js. A WebGL-capable browser is needed for the 3D office; Git is needed to clone the repository.

Clone the repository outside the skill discovery tree. Install its checked public files as one local skill. Run the installation command again after updating the source.

```sh
git clone 'https://github.com/<owner>/<repo>.git' /path/to/skills/swarm-factory
python3 /path/to/skills/swarm-factory/tools/package_release.py --install-local
```

Then use the skill in Codex:

```text
$swarm Implement this feature, split independent work, and review the deliverables before handoff.
$swarm Investigate these questions and save a report with supporting evidence.
$swarm Open the dashboard.
```

The skill uses the name `swarm`; it does not register a built-in `/swarm` command. If native subagent tools are unavailable, the dashboard alone cannot provide collaboration.

## Swarm HQ: a companion dashboard

Swarm HQ reads the selected chat and its child sessions and shows members, activity, relationships and a shared message board. Its office layout follows the actual workflow: the coordinator occupies the first cell of a two-column grid, with one room per stage. Workers and reviewers deliver files directly to the recipient's desk.

**Dashboard policy in 1.4.0:** the board starts together with the requirement and opens once the service is ready; an existing matching service is reused first.

**Dashboard update in 1.2.0:** declared empty stage rooms now start with three physical workstations, including fresh runs and old zero-seat inventories. Rooms expand as needed and retain their peak capacity when people leave. The dynamic rooms, recruitment, explicit dismissal and direct coordinator routes introduced in 1.1.0 remain available. See the [changelog](CHANGELOG.md).

Task completion is distinct from dismissal. Departure releases a seat but preserves history, rooms and desks for reuse; it does not stop native execution. The same browser and service origin can restore inventory for the same `runId` + `since`; explicit stage removal is a separate action. Desk identities remain stable, though earlier-row growth can move later rows.

These screenshots use **isolated illustrative members and messages**. They show the interface, not proof of native dispatch or receipt. The interface is currently primarily in Chinese.

![Illustrative Swarm HQ stage rooms](docs/images/factory-overview.jpg)

![Illustrative shared board and delivery states](docs/images/shared-board.jpg)

To monitor the skill project itself:

```sh
cd /path/to/skills/swarm-factory
python3 factory.py check
python3 factory.py serve --thread-id 'REAL_ROOT_CHAT_ID' --port 54267
```

The default address is [http://127.0.0.1:54267/](http://127.0.0.1:54267/). `factory.py` always uses its own directory as the workspace. For another project, use the script directly:

```sh
python3 /path/to/skills/swarm-factory/scripts/swarm_board.py serve \
  --workspace /path/to/your/project --thread-id 'REAL_ROOT_CHAT_ID' --port 0 \
  --runtime-file /path/to/your/project/work/swarm/dashboard-runtime.json
```

Use the actual main chat ID and returned URL. `--port 0` selects an available port; omitting `--thread-id` discovers the latest active root chat matching the workspace, which you should verify. Set `--since 'ACTUAL_ISO_TIMESTAMP'` to resume an explicit time window. Keep the service session running; stop your known service with Ctrl+C.

- [Dashboard guide](references/dashboard.md): startup, public `dashboard-members.json` stage/member configuration, room inventory, browser cache, data scope and visual checks.
- [Shared board and host bridge](references/shared-board.md): file handoffs, mentions, native ownership, delivery receipts and bridge lifecycle.

## Delivery and data boundaries

An **online Codex host bridge** lets mentions reach the current coordinator for native dispatch. Running Python alone does not supply host tools. Offline mentions stay queued. `queued` means saved; `dispatched` means the native dispatch tool succeeded; `received` means the target actually read and acknowledged the handoff. A file animation or accepted coordinator notification is not a native receipt. The bridge cannot promise to remain alive across cancellation, context changes or app restarts.

The dashboard binds to **127.0.0.1**, uses bundled assets and does not upload session data. It shows public metadata, visible messages and explicit briefs, without exposing hidden reasoning or decrypting encrypted native messages. Native telemetry is read-only; shared-board files are writable local team data under the project's `work/swarm/`, while layout inventory is cached separately in the browser. Monitoring and animation do not call a model; actual agent work can. The dashboard does not replace native approval or stop controls.

## Project and checks

[`SKILL.md`](SKILL.md) is the workflow entry point. `scripts/` contains the dashboard, handoff helpers and optional model-free batch checks; see the [batch script guide](references/shared-board.md#固定批次脚本). `assets/` contains the office and Three.js, `references/` the detailed guides, and `tests/` the checks. Version metadata lives in `VERSION` and `RELEASE.json`. Local `work/`, `outputs/` and `archive/` data stays outside the published source.

From the repository root, run the core checks (the layout check also needs Node.js):

```sh
python3 factory.py --version
python3 factory.py check
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/office-layout.mjs
```

These cover release scope and version metadata, batch consistency and sealing, stage assignment, employment, layout, inventory and route geometry. They do not prove native dispatch, receipt or semantic approval.

Optional browser checks require Playwright and a local page server; see [publication notes](PUBLISHING.md) for setup.

## License and publication

The project license has not yet been selected by the repository owner. See [publication notes](PUBLISHING.md) for the publication and licensing handoff.

Bundled **Three.js 0.187.0** uses its [MIT license](assets/vendor/three/LICENSE); see [version metadata](assets/vendor/three/version.json).
