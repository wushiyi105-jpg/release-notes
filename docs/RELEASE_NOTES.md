# Release Notes v0.1.3

署名与版本元数据补丁；业务逻辑与 v0.1.2 相同，保留 v0.1.2 tag 和 Release 不动。

## 本次变更

- 按 `signature-map.md` 修正作者联系方式：`罗之之 · 15071889700`。
- 同步修改 `README.md`、`README.en.md`、`templates/help.html`。
- 版本元数据同步到 `0.1.3`：`pyproject.toml`、`release_notes/__init__.py`、`/health` 断言和导出 manifest 默认值。
- 未修改业务规则、数据库迁移、页面布局、导出格式或测试集。

## 验证

- 本地：`32 passed`，coverage 81%，ruff 通过，mypy 21 source files 通过。
- master CI [46574552941](https://github.com/wushiyi105-jpg/release-notes/actions/runs/46574552941)：Python 3.10 / 3.12 均为 32/32，Docker `/health` 成功。首个提交 `35cfcd7` 因 `uv.lock` 未同步 0.1.3 失败；补锁文件后同一提交树通过。
- tag CI [46574778077](https://github.com/wushiyi105-jpg/release-notes/actions/runs/46574778077)：quality、Docker / health、Release assets 全部成功；两个 Python job 的 JUnit 均为 32/32、coverage 80.80%。
- GHCR `ghcr.io/wushiyi105-jpg/release-notes:0.1.3` digest `sha256:1ce86794d116d276a69a5fc44e89f9fa28f986aaf5fbd1bd26ddd6951890840b`。
- Release `464275793`：`release-notes-v0.1.3.zip` 3,276,365 bytes，SHA-256 `a1af810f93c2e2d514f7f7b964160703be8d4351878847b451ccbc4cf31e0c25`；`.sha256` 99 bytes。

## 产物与作者路径

- 作者路径清单与文件摘要：`docs/SIGNATURE-AUDIT.md`。
- 帮助页真实 HTTP 响应：`docs/SIGNATURE-HELP-0.1.3.html`，HTTP 200，2,708 bytes，SHA-256 `ba2f179507c5ea80d56274878572580839a3873435f42c6ac17286434b4119ef`；正文只出现 `罗之之` / `15071889700`。
- `/health` 实跑返回 `{"status":"ok","version":"0.1.3","release":"v0.3.0","changes":12,"needs_review":1}`。
- 业务产物格式、种子数据、示例导出和数据库结构不变；示例 ZIP 因版本号位数变化为 8,200 bytes，SHA-256 `3b90ea94ce68c0cd93280deef290ed42599851fbb7e90fdc13a3492354fecab5`。

## 已知边界

- 本地单机版，无登录、角色权限或签名审计。
- 真实模型连接未由开发者 Key 代验；CI 不调用第三方模型。
- 真实用户试用、弱网、手机键盘展开、Safari/旧安卓仍需实测。
