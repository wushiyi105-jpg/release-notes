# Release Notes

[![test](https://github.com/wushiyi105-jpg/release-notes/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/wushiyi105-jpg/release-notes/actions/workflows/test.yml)

**发版台。把提交和 PR 清单合并成用户看得懂的版本说明，标出兼容变更和发布阻塞；用户版、维护者版和每一条来源留在同一份可复核记录里。**

Release Notes 只处理一个明确时刻：这一版到底改了什么、升级前要做什么、每条改动能回到哪条来源。输入是 `change_id,source_kind,source_id,title,description,category,impact,compat,url` 的 CSV；输出是用户版、维护者版、改动表、来源表、manifest 和固定 ZIP。

## 这次交付的真实样例

当前种子库是一份虚构的双版本发版记录，页面、CLI、`examples/` 和 `/health` 使用同一份数据库结果：

- **当前版本** `REL-20261205` / `v0.3.0`，标题「更清楚的导出，更稳妥的升级」，状态 `draft`，revision `4`，上一版 `v0.2.4`，计划 `2026-12-05`，来源区间 `2026-11-18..2026-12-01`。
- **历史版本** `REL-20261121` / `v0.2.4`，标题「导出稳定性与安装修复」，状态 `confirmed`，revision `3`，上一版 `v0.2.3`，计划 `2026-11-21`。
- **14 条来源合并成 12 条改动**：`C-01` 到 `C-12`；`C-02` 由 PR #142 + commit `f2a9c31` 合并，`C-04` 由 PR #144 + commit `e4b7d20` 合并。
- **统计**：来源 14、改动 12、合并 2、用户可见 10、兼容 3、待补 1、仅维护者 1、发布阻塞 1。
- **3 条兼容变更**：`C-03` 移除 v1 导出接口、`C-04` 配置键 `EXPORT_DIR` 改为 `REPORT_DIR`、`C-05` CSV 日期列统一为 ISO 8601。
- **当前唯一阻塞**：`C-07`「补充 Docker 安装说明」的 `description` 为空，状态 `needs_review`，会拦住整版确认。
- **仅维护者可见**：`C-08`「升级 Markdown 渲染依赖」，分类和影响范围都是内部。
- 种子里的来源链接统一是 `https://example.com/release-notes/...`，属于演示数据，不是真实 PR；真实使用时换成自己的提交或 PR 链接。

## 跑起来

```powershell
uv sync --locked --default-index https://pypi.org/simple
uv run python -m release_notes seed --reset
uv run python -m release_notes web --port 8000
```

打开 `http://127.0.0.1:8000`。

- 数据库默认 `data/release-notes.db`，可用 `RELEASE_NOTES_DB` 覆盖。
- `seed --reset` 会清空业务表并重建样例，只用于本地演示；不要对真实发版记录执行。
- 旧库只有 `records` 表时，`init_db()` 会补建新的发版稿表，旧记录保留；正式升级仍建议先跑 `alembic upgrade head`（`0001` → `0002`）。

其他命令：

```powershell
uv run python -m release_notes summary
uv run python -m release_notes doctor
uv run python -m release_notes export --out examples
uv run python -m release_notes demo --json
```

`doctor` 当前输出：

```text
version=0.1.5 status=ok release=v0.3.0 changes=12 sources=14 compat=3 needs_review=1 blockers=1
```

## 一条完整路径

1. **导入来源** `/app/import`：填写版本号、标题、上一版、计划日期和来源区间，粘贴 CSV 或上传文件。一个 `change_id` 可以有多行来源，系统按 `change_id` 合并，保留每个来源链接；缺列、非法分类、重复来源或坏日期会返回具体错误，不落库。
2. **核对工作台** `/app`：左侧按原始顺序列出 12 条改动，展开看来源、影响范围和兼容说明；右侧是同一份数据的用户版预览。顶部先显示 14/12/3/1 计数和阻塞项。
3. **编辑措辞** `/app/releases/{release_id}/changes/{change_id}`：修改标题、原始说明、分类、影响、兼容标记、用户版说明、维护者备注和状态。保存会推进整版 revision；旧页面再次提交返回 409，不覆盖新内容。
4. **确认这一版** `/app/releases/{release_id}/confirm`：有阻塞时按钮禁用；`C-07` 补齐说明后状态改为 `included`，才允许确认。确认后版本变为 `confirmed`，页面只读。
5. **导出双版本** `/app/releases/{release_id}/export`：用户版只保留可读结论和升级动作，维护者版保留全部来源、内部改动和发布阻塞；两份文件、两张 CSV、manifest 和 ZIP 来自同一次计算。
6. **回看旧版** `/app/releases`：查看 `v0.2.4` 的已确认版本和 `v0.3.0` 的草稿；旧版 `v0.1.1` 的 `/app/run`、`/app/records/{id}`、`.csv`、`.md` 仍可读。

## 真实产物

`examples/` 由当前种子库真实导出，不是手工拼的样例：

```text
examples/
  user-notes.md          用户版，10 条用户可见改动 + 3 条升级前提醒
  maintainer-notes.md    维护者版，12 条全量 + 内部项 + 阻塞项
  changes.csv            12 条改动（含分类、影响、兼容、状态）
  source-changes.csv     14 条来源到改动的对照
  manifest.json          产品版本、release、计数、12 条改动和来源
  SHA256SUMS.txt         6 个文件的 SHA-256
  release-pack.zip       固定顺序与时间戳的 6 条目 ZIP
```

当前文件大小与哈希：

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `user-notes.md` | 2854 | `97d62d4621d13c6d985952b7582777675bcb9f2c893b3fe827d9877d3476d80d` |
| `maintainer-notes.md` | 5195 | `aa6f7e55e3c3fb94b745eeed3ca94d9772e4afb77e8e00e42a35528a81da92f6` |
| `changes.csv` | 2015 | `b0cb6e0ce22b300cf78700c17cc3dfe9050ca8eee9cded154ec2155e9cbf0861` |
| `source-changes.csv` | 3269 | `a78af7e70592bded21d3b52759fca2f16cf7795d8ff8d54f10ff1e1288776ab0` |
| `manifest.json` | 7418 | `7efa121734c2812793a3c5a3599401fe6e0a30b63a862fb74d981220bb151552` |
| `release-pack.zip` | 8200 | `3b90ea94ce68c0cd93280deef290ed42599851fbb7e90fdc13a3492354fecab5` |
| `SHA256SUMS.txt` | 492 | 由 `export` 现场重算 |

ZIP 内 6 个条目：`SHA256SUMS.txt`、`changes.csv`、`maintainer-notes.md`、`manifest.json`、`source-changes.csv`、`user-notes.md`；同一数据库状态两次导出由 domain 测试验证字节一致。

## 规则与边界

- 纯函数在 `release_notes/domain/release.py`：CSV 解析、按 `change_id` 合并、分类/影响/兼容规范化、字段校验、统计与阻塞项、用户版/维护者版 Markdown、changes CSV、source-changes CSV、manifest、确定性 ZIP 和 SHA-256。
- 分类只有 `breaking / feature / fix / perf / docs / internal`；影响只有 `all / api / self_hosted / internal`；兼容只有 `none / breaking / deprecated`。
- 合并只按 `change_id`：同一 `change_id` 的多行来源合为一条改动，来源表保留每一行；不按标题相似度猜测合并。
- 用户版排除 `internal` 和 `needs_review`；维护者版保留全量，并单列内部改动、待补说明和阻塞。
- `compat=breaking` 必须有升级动作；`status=included` 必须有原始说明和用户版说明；否则保存为 `needs_review` 并拦住确认。
- 不调用 GitHub API，不自动创建 Release，不替用户判断“能不能发”；这一版只整理和核对发版说明。
- 旧版记录仍保留在同一个 SQLite 的 `records` 表；新版业务表是 `releases / changes / source_refs / release_exports / activity_log / assistant_drafts`。

## AI 助手

`/app/assistant` 只把一段发版说明或提交清单整理成字段候选和改动 CSV：分类、兼容标记、标题、描述和来源。输出在页面标「待核对」，不会直接写正式发版稿；用户确认后回到导入页走原表单校验。

`/app/settings/ai` 保存 OpenAI 兼容的 Base URL、模型名和 Key，Key 用 Fernet 密文本机保存，页面只显示末四位。保存配置不请求模型；“测试连接”才发一次最小请求；未配置、鉴权失败、限流、超时、空内容或 JSON 错误都有明确状态，用户可手填继续。CI 不调用第三方模型，真实模型连接需要你用自己的 Key 主动验证。

## 工程

FastAPI + Jinja2 + SQLite + SQLAlchemy 2.x + Alembic + Pydantic + Typer，Python ≥3.10。

```text
release_notes/domain/      CSV、合并、分类、兼容、统计、Markdown、ZIP
release_notes/app/         发版稿用例、字段候选、旧版兼容
release_notes/ports/       Store 与 ModelClient 协议
release_notes/adapters/    SQLAlchemy/SQLite、OpenAI 兼容客户端
release_notes/iface/       FastAPI 路由、产品配置、Fernet 设置存储
```

本地检查：

```powershell
uv run ruff check .
uv run mypy release_notes
uv run pip-audit
uv run pytest --cov=release_notes --cov-report=term-missing --cov-fail-under=70
uv run alembic upgrade head
```

本机当前结果：`33 passed`，coverage `81.25%`，mypy `21 source files` 通过，ruff 通过，pip-audit `No known vulnerabilities found`；同一套测试在 Python 3.10.22 也 `32 passed`。

CI 在 Python 3.10 / 3.12 上跑锁依赖、Ruff、mypy、pip-audit、pytest + coverage（≥70%）、空库迁移、种子、`doctor`、真实导出断言；tag 时构建 GHCR 镜像并发布 Release 资产（含同提交 JUnit 和证据包）。

已发布 [v0.1.4 Release](https://github.com/wushiyi105-jpg/release-notes/releases/tag/v0.1.4)，镜像 `ghcr.io/wushiyi105-jpg/release-notes:0.1.4`；本补丁补设置页保存提示、刷新回访与桌面/手机同提交证据，业务逻辑、迁移和导出格式不变。

## 已知边界

- 本地单机版，无多用户登录、角色权限或签名审计；多人部署前必须补身份与权限层。
- 种子是虚构数据，`example.com` 链接不是真实 PR；真实使用时需要替换成自己的来源。
- 不接 GitHub API，不自动抓取 PR/commit，也不自动发布 GitHub Release；当前入口是 CSV 和手工编辑。
- 真实模型连接未由开发者 Key 代验；真实用户试用、弱网、手机键盘展开、Safari/旧安卓仍需实测。
- 当前样例只覆盖一条主流程；多版本并行、超大 CSV（>1 MB）和附件保存不在本版范围。

## 界面证据

以下为本机实跑、Playwright + Chromium 无头截图的真实页面，不是效果图：

![工作台 1280](assets/shots/02-workbench-1280.png)

![导入与最小 CSV 1280](assets/shots/03-import-1280.png)

![双版本导出 1280](assets/shots/08-exports-1280.png)

![手机导出 390](assets/shots/09-exports-390.png)

- 31 张截图覆盖落地页、工作台、导入、改动编辑、导出、AI 助手、模型设置、版本档案、已确认版本、400、真实 409、404、设置页保存/刷新，以及 768/390/360 三种宽度。
- 1280 / 768 / 390 / 360 的页面 `scrollWidth` 均等于 `innerWidth`，页面无横向溢出；导出文件表在 390 下是容器内横滑（表宽 620、容器 324），旁边保留表头。
- `assets/demo.gif` 是 390×844 的真实浏览器轨迹：落地页 → 工作台 → 展开改动 → 编辑 → 保存 → 导出 → 用户版下载 → 返回工作台，共 8 帧。
- 指标见 `assets/shots-metrics.json`，清单与 409 说明见 `docs/UI-EVIDENCE.md`。

## 作者

罗之之 · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 15071889700

## 许可

MIT。
