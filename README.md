# Swarm Factory

English · [简体中文](README.zh-CN.md)

**1.1.0 · 2026-11-28**

A **Codex native multi-agent collaboration skill**, inspired by Gemini Swarm and adapted to Codex's own subagent, messaging and waiting tools. It turns a larger task into clear assignments, file-based handoffs and independent review, with a lightweight main chat coordinating the work.

This independent adaptation runs actual work through Codex native agents, without calling Gemini or Antigravity. **Swarm HQ**, the local pixel office dashboard, is a companion view.

## What it helps with

Use the skill for work that benefits from clear ownership and a second pair of eyes: implementing a feature across separate modules, investigating several independent questions, producing a document with a separate reviewer, or coordinating a multi-step delivery.

The goal is to keep detailed work close to the people doing it. The main chat gets concise progress and evidence paths, while workers retain full artifacts and reports on disk. Simple or tightly dependent tasks do not need artificial parallelism.

## How the skill works

1. **The main chat coordinates.** It defines the goal and acceptance criteria, assigns non-overlapping ownership, manages dependencies and dispatches native agents. It handles exceptions and user updates.
2. **Workers produce the deliverables.** Implementation, writing, investigation, integration and full reports belong to workers. Large inputs are passed as file paths for them to read, rather than copied through the coordinator.
3. **Handoffs stay short.** Each task reports around five lines: status, artifact paths, actual verification scope/results, evidence paths and blockers. Full text, code, diffs and logs stay in files; shared-board posts carry summaries and pointers.
4. **A separate agent reviews.** A reviewer who did not implement or integrate the work checks the real artifacts and runs appropriate validation. Confirmed issues return to the author, followed by review of the fix. The main chat uses the review conclusion and evidence to decide whether delivery is ready.

These are coordination rules, not automatic context clearing or a guarantee of unlimited concurrency. The skill follows the native tools, permissions and available agent slots. See the complete [skill instructions](SKILL.md).

## Install and start

You need **Python 3.10+**, Codex native collaboration tools for actual agent work, and local Codex session records for the dashboard. The service uses Python's standard library and bundles Three.js. A WebGL-capable browser is needed for the 3D office; Git is needed to clone the repository.

Clone the GitHub repository and link the directory containing `SKILL.md`. Replace `<owner>/<repo>` with the actual repository owner/name and the local path with your own. Use an unused skill destination or deliberately update your existing installation:

```sh
git clone 'https://github.com/<owner>/<repo>.git' /path/to/skills/swarm-factory
mkdir -p "$HOME/.agents/skills"
ln -s /path/to/skills/swarm-factory "$HOME/.agents/skills/swarm"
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

**New in 1.1.0:** dynamic stage rooms and navigation; recruitment and explicit dismissal; retained empty rooms and desks for reuse; a short desk-to-TV route for the coordinator that updates when status changes mid-walk; clearer task ownership, concise handoffs and bilingual documentation. See the [changelog](CHANGELOG.md).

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

[`SKILL.md`](SKILL.md) is the workflow entry point. `scripts/` contains the dashboard and handoff helpers, `assets/` the office and Three.js, `references/` the detailed guides, and `tests/` the checks. Version metadata lives in `VERSION` and `RELEASE.json`. Local `work/`, `outputs/` and `archive/` data stays outside the published source.

From the repository root, run the core checks (the layout check also needs Node.js):

```sh
python3 factory.py --version
python3 factory.py check
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/office-layout.mjs
```

These cover version metadata, stage assignment, employment, layout, inventory and route geometry. They do not prove native dispatch or receipt.

Optional browser checks require Playwright and a local page server; see [publication notes](PUBLISHING.md) for setup.

## License and publication

The project license has not yet been selected by the repository owner. See [publication notes](PUBLISHING.md) for the publication and licensing handoff.

Bundled **Three.js 0.187.0** uses its [MIT license](assets/vendor/three/LICENSE); see [version metadata](assets/vendor/three/version.json).
