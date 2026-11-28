# Publish from another computer / 在另一台电脑发布

This guide is for the project owner to prepare and push the source to their own GitHub repository. No GitHub account, repository, remote or authorization was created here. The source directory contains no Git history or local chat data.

本指南供项目所有者在另一台电脑确认内容并推送到自己的 GitHub 仓库。当前交接只准备源码，没有代为登录、创建仓库或上传；源码不带 Git 历史和本地聊天数据。

## 1. Confirm ownership and license / 确认权属与许可

No project-level license has been selected. [LICENSE.example](LICENSE.example) is a candidate copied from the [OSI MIT template](https://opensource.org/license/mit), with year and copyright-holder placeholders. It is not an active project license and does not establish permission to release third-party or employer-owned work.

Choose the project's license after confirming your rights and any applicable approvals. If you choose MIT, replace `<YEAR>` and `<COPYRIGHT HOLDER>` with the appropriate values and rename `LICENSE.example` to `LICENSE`. If you choose another license, replace the candidate with that license's official text. Update this guide and the project documentation to state the actual choice. Do this before the public push; no automated command below selects a license for you.

尚未选定项目许可证。先确认代码、文档和图片的权属及必要授权，再决定采用什么许可证。若选择 MIT，填写候选文件中的年份与权利人后改名为 `LICENSE`；若选择其他许可，使用其官方文本替换候选文件，并同步许可说明。以下命令不会替你决定授权。

Preserve [Three.js's bundled MIT license](assets/vendor/three/LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) regardless of the project license you choose.

## 2. Check the source / 检查源码

Install Python 3.10+, Git, and Node.js for the layout check. Actual collaboration also needs Codex native subagent tools. The dashboard uses Python's standard library and bundled Three.js; a WebGL browser is needed for the 3D view.

Open a terminal in the directory containing `SKILL.md`, then run:

```sh
python3 factory.py --version
python3 factory.py check
python3 tools/package_release.py --check
python3 -m unittest discover -s tests -p 'test_*.py'
node tests/office-layout.mjs
```

Core checks cover source completeness, release metadata, stage ownership, employment, inventory and geometric routes. They do not prove native execution or delivery receipts. Inspect README links and the screenshots too; the screenshots contain generic isolated fixtures.

The local `.gitignore` excludes runtime/evidence directories and distribution output. Before committing, inspect the files to be staged. Do not add `work/`, `outputs/`, `archive/`, `dist/`, session records, personal paths, local configuration, API keys or tokens. No credentials belong in repository URLs or committed files.

源码检查通过后仍应确认待提交文件。不要提交运行记录、个人配置、会话资料、密钥或令牌；链接中的用户名/仓库名由你自行填写，凭据交由 Git 的正常认证方式处理。

Run `python3 tools/package_release.py` to build the stable distribution at `dist/swarm-factory-1.3.1.zip`, along with its SHA-256 checksum and per-file manifest. To prepare a GitHub source handoff, use `python3 tools/package_release.py --source`, which produces `dist/swarm-factory-1.3.1-github-source.zip` from the same release allowlist. Keep older release artifacts.

运行上述打包命令可生成带 SHA-256 和逐文件清单的源码交接包，旧版本产物保留。Ferry 发布应使用从同一已验证白名单复制出的隔离源码目录，额外保留 `.ferryignore`；在隔离目录执行 `ferry skill lint` 后再发布，身份保持现有 `swarm`。不要从含运行数据的工作目录直接发布，也不要借发布覆盖正在使用的安装或迁移活任务。

## 3. Optional browser checks / 可选浏览器检查

These checks use isolated fixtures in their own headless browser and save artifacts under ignored `work/swarm/browser-checks/`. They do not submit to a production message bus or navigate an existing user tab.

Install Playwright in a separate tools directory of your choice and install its Chromium browser there. Set `PLAYWRIGHT_MODULE` to the absolute path of that installation's `node_modules/playwright`, or make `playwright` available through Node's module resolution. `CHROME_PATH` optionally selects another compatible Chromium executable. `SWARM_TEST_OUTPUT` optionally selects an evidence directory; keep it outside tracked source. No Playwright dependency is required at runtime.

In one terminal, serve the project files locally (no real Codex records are needed):

```sh
python3 -m http.server 54267 --bind 127.0.0.1
```

In another terminal in the project directory, run:

```sh
node tests/hq-browser.cjs
node tests/hq-employment.cjs
node tests/hq-grid.cjs
node tests/hq-grid-exit.cjs
node tests/hq-control-route.cjs
```

`SWARM_BASE_URL` can select another local port. The tests intercept `/api/state` and disable streaming; the static server only provides assets. For a static server, open `/assets/board.html` rather than the directory listing. The scripts add that page path themselves. Stop only the temporary server you started after testing.

浏览器检查是可选开发工具，使用隔离样例，不代表真实原生派发成功。运行服务前可选择空闲端口，测试结束后关闭自己启动的临时服务。

## 4. Initialize and push / 初始化并推送

Create an empty repository under your GitHub account or organization using GitHub's own interface. Replace `<owner>` and `<repo>` in both README installation examples and the remote command below with your actual repository. The placeholder URL is intentionally not a configured remote.

在 GitHub 中自行创建空仓库，并将两份 README 安装示例及下方命令里的 `<owner>`、`<repo>` 替换为实际目标。确认许可后，在源码根目录执行：

```sh
git init -b main
git add .
git diff --cached --stat
git diff --cached --name-only
```

Review the staged file list before continuing. Confirm the chosen `LICENSE` is present, placeholders are resolved and private/generated files are absent. Then:

```sh
git commit -m "Release Swarm Factory 1.3.1"
git remote add origin 'https://github.com/<owner>/<repo>.git'
git push -u origin main
```

Git will use the authentication configured on that computer. If Git rejects the push or the repository already has history, inspect and reconcile it first; this guide does not use force pushes. Set your own Git author name/email on that computer if needed, rather than copying another machine's identity.

## 5. Tag and release / 标签与 GitHub Release

After the checked source is committed and pushed:

```sh
git tag -a v1.3.1 -m "Swarm Factory 1.3.1"
git push origin v1.3.1
```

In the GitHub repository, create a release from `v1.3.1`, title it **Swarm Factory v1.3.1**, and use [docs/releases/v1.3.1.md](docs/releases/v1.3.1.md) as the English/Chinese release description. Confirm the chosen license is recorded before publishing. The GitHub-generated source downloads will represent the tagged commit; they are separate from any local handoff ZIP.

在仓库页面基于 `v1.3.1` 创建 Release，标题使用 **Swarm Factory v1.3.1**，正文可复制上述中英文发布说明。发布前确认许可已明确。此流程由你在另一台电脑完成，这里不代为登录或上传。
