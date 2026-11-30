# 参考记录

本仓从 `wushiyi105-jpg` 的空仓起步，没有 fork、没有导入上游历史、没有复制第三方整套代码或界面。

## 1. Release Drafter · 任务结构

- 仓库：https://github.com/release-drafter/release-drafter
- 许可：ISC。
- 查阅时间：2026-12-01；默认分支快照 `18706c7`。
- 查阅范围：公开 README、配置说明和「按 PR 标签生成草稿、发布前人工确认」的任务结构。
- 借鉴：把改动来源、分类和草稿/确认状态分开；同一改动保留来源；发布前必须人工核对。
- 本仓实现：没有接入 GitHub API，也没有复制其配置或模板；用自有 CSV、`domain/release.py`、SQLite 发版稿和 Jinja 工作台重写。种子链接使用 `example.com` 明确标注为演示数据。

## 2. FastAPI 官方全栈项目 · 工程结构

- 仓库：https://github.com/fastapi/full-stack-fastapi-template
- 许可：MIT。
- 查阅时间：2026-12-01；默认分支快照 `f8c6c14`。
- 查阅范围：`backend/app/api/`、`backend/app/tests/`、`.github/workflows/`（公开默认分支快照）。
- 借鉴：路由只装配输入、用例承接业务、测试用临时数据库、CI 锁依赖后依次跑检查。
- 本仓实现：`domain / app / ports / adapters / iface` 分层；Web 与 CLI 共用 `store.current_release()`；测试使用临时 SQLite；CI 用 `uv sync --locked`、ruff、mypy、pip-audit、pytest 和空库迁移。

## 依赖许可

FastAPI（MIT）、Uvicorn（BSD-3-Clause）、Jinja2（BSD-3-Clause）、SQLAlchemy（MIT）、Alembic（MIT）、Pydantic（MIT）、Typer（MIT）、httpx（BSD-3-Clause）、cryptography（Apache-2.0 OR BSD-3-Clause）。无第三方图片、字体或数据集，界面使用系统字体。
