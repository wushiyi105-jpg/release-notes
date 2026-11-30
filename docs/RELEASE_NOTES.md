# Release Notes v0.1.2

发版说明工作台，从 v0.1.1 的「采购发版说明 CSV 对齐器」重做。

## 本次交付

- 改动来源 → 分类/兼容核对 → 用户版与维护者版发版稿 → 可追溯导出的完整主流程。
- 种子 `v0.3.0`：14 条来源 → 12 条改动，合并 2，用户可见 10，兼容 3，待补 1，仅维护者 1，阻塞 1。
- `C-07` 缺原始说明，状态 `needs_review`，会拦住确认；`C-08` 只在维护者版出现。
- 3 条兼容变更：`C-03` 移除 v1 导出接口、`C-04` 配置键改名、`C-05` CSV 日期统一 ISO 8601。
- 真实导出 7 个文件：用户版、维护者版、changes CSV、source-changes CSV、manifest、固定时间戳 ZIP、SHA256SUMS。
- 26 张 1280/768/390/360 真实浏览器截图、真实 400/409/404、390×844 8 帧 GIF。
- 非 root Dockerfile、GHCR 镜像、Python 3.10/3.12 CI 矩阵、空库迁移、导出断言与 Release 资产。

## 真实样例

当前种子库是虚构数据，页面、CLI、`examples/` 和 `/health` 使用同一份数据库结果：

- 当前版本：`REL-20261205` / `v0.3.0` / draft / revision 4。
- 历史版本：`REL-20261121` / `v0.2.4` / confirmed / revision 3。
- 来源 14，改动 12，合并 2；用户可见 10，兼容 3，待补 1，仅维护者 1，阻塞 1。
- 来源链接是 `https://example.com/release-notes/...`，不是实际 PR。

## 产物

- `examples/user-notes.md`：2,854 bytes，SHA-256 `97d62d4621d13c6d985952b7582777675bcb9f2c893b3fe827d9877d3476d80d`
- `examples/maintainer-notes.md`：5,195 bytes，SHA-256 `aa6f7e55e3c3fb94b745eeed3ca94d9772e4afb77e8e00e42a35528a81da92f6`
- `examples/changes.csv`：2,015 bytes
- `examples/source-changes.csv`：3,269 bytes
- `examples/manifest.json`：7,418 bytes
- `examples/release-pack.zip`：8,202 bytes，SHA-256 `d03a8f285a75a7ad378b9b504aa804af98f9d3235ba6ac1a89fcc2dae2b435f4`
- `examples/SHA256SUMS.txt`：6 个文件的哈希

同一数据库状态两次导出字节一致；ZIP 使用固定顺序与时间戳。

## 验证

- `uv run pytest -q --cov=release_notes --cov-report=term-missing --cov-fail-under=70 --junitxml=pytest.xml`：32 passed，coverage 80.80%。
- `uv run mypy release_notes`：Success，21 source files。
- `uv run ruff check .`：All checks passed。
- `uv run pip-audit`：No known vulnerabilities found。
- Python 3.10.22 环境：32 passed。
- 空库 `alembic upgrade head`、`seed --reset`、`doctor`、`summary`、两次 `export` 字节一致和 ZIP 条目断言已本地跑通。
- GitHub Actions push run [46507718522](https://github.com/wushiyi105-jpg/release-notes/actions/runs/46507718522)：Python 3.10 / 3.12、Docker `/health` 均成功。
- Tag `v0.1.2` run [46508107697](https://github.com/wushiyi105-jpg/release-notes/actions/runs/46508107697)：quality、Docker / health、Release assets 三个 job 全部成功；空库迁移、seed、doctor、summary、双导出断言与容器健康检查在 CI 跑通。
- GHCR `ghcr.io/wushiyi105-jpg/release-notes:0.1.2` 与 `:latest` 同 digest `sha256:0a6debb68cbd70b9d49911c0175a45fd46dc263d52ff412134269f262f050656`。
- Release 资产 `release-notes-v0.1.2.zip`：3,273,756 bytes，SHA-256 `40014a135c9e847d96543b96b83162bfdeefe725aed9e5de3ac94390b36e7288`；含 26 张截图、GIF、`pytest.xml`（32 tests, 0 failures）和 `pytest.log`。
- 1280 / 768 / 390 / 360 页面无横向溢出；390 导出文件表在容器内横滑。
- 真实 409：旧页面 `r5` 提交，当前已到 `r6`，页面显示「没有覆盖任何已保存的数据」。

## 已知边界

- 本地单机版，无登录、角色权限或签名审计。
- 产品本身不调用 GitHub API；发布由本仓 tag 工作流生成 GitHub Release 和 GHCR 镜像，输入仍是 CSV 和手工编辑。
- 真实模型连接未由开发者 Key 代验；CI 不调用第三方模型。
- 真实用户试用、弱网、手机键盘展开、Safari/旧安卓仍需实测。
