# AGENTS

本仓遵守 `docs/PRODUCT_STANDARD.md`（《新项目立项与商用交付标准 v1.3》）。

## 边界

- 业务规则只在 `release_notes/domain/release.py` 的纯函数；Web、CLI、导出共用同一份 `store.current_release()` 结果。
- 产品运行时不调用 GitHub API、不替用户判断“能不能发”；导入、编辑、确认、导出是主流程。发布由本仓 tag 工作流负责生成 GitHub Release 和 GHCR 镜像。
- 用户版排除 `internal` 和 `needs_review`；维护者版保留全量、内部项和阻塞项。两种版本从同一次计算生成。
- 合并只按 `change_id`；不要按标题相似度猜合并，也不要把模型抽取直接写进正式发版稿。
- 助手只给字段候选，页面标“待核对”；用户确认后走 `/app/import` 的原有校验。
- 第三方参考只记思路，不复制代码、历史或整套界面。种子链接是 `example.com` 演示数据，不是真实 PR。

## 数据

- SQLite 表：`releases`、`changes`、`source_refs`、`release_exports`、`activity_log`、`assistant_drafts`；旧 `records` 表保留。
- 迁移 `0001` → `0002` 必须保留旧记录；空库 CI 从 `alembic upgrade head` 建到当前版本。
- 旧版兼容入口：`POST /app/run`（旧列 `id,title,kind,compat,pr`）、`/app/records`、`/app/records/{id}`、`.csv`、`.md`。
- 默认库 `data/release-notes.db`；`RELEASE_NOTES_DB` 覆盖。`seed --reset` 只用于本地演示。

## 提交前

```powershell
uv sync --locked --default-index https://pypi.org/simple
uv run ruff check .
uv run mypy release_notes
uv run pip-audit
uv run pytest --cov=release_notes --cov-report=term-missing --cov-fail-under=70
uv run alembic upgrade head
```

- 本机全局 uv 默认镜像可用；如果锁文件被改写成非 PyPI 源，执行 `UV_DEFAULT_INDEX=https://pypi.org/simple uv lock` 后重新检查。
- UI 证据用 `uv run --with playwright==1.57.0 --with pillow==11.3.0 python scripts/capture_ui.py`；脚本会重建 `data/ui-evidence.db`、清空并重截 `assets/shots`，不进入运行时依赖。
- 真实 409 由同一页面保留旧 revision、另一个请求推进后旧页面提交触发；不要把它改成前端假提示。
- 截图和 GIF 必须来自当前提交；页面级 `scrollWidth` 不得大于 `innerWidth`。导出文件表允许在 `.table-wrap` 内横滑。

## CI

- `.github/workflows/test.yml` 在 Python 3.10 / 3.12 上跑锁依赖、ruff、mypy、pip-audit、pytest + coverage、空库迁移、seed/doctor、导出断言。
- Docker job 构建非 root 镜像并检查 `/health`；tag 推 GHCR。
- Release job 打包 README、CHANGELOG、Dockerfile、docs、examples、26 张截图、GIF、metrics 和同提交 JUnit。
