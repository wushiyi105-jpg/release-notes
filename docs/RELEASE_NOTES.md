# Release Notes v0.1.3

署名与版本元数据补丁；业务逻辑与 v0.1.2 相同，保留 v0.1.2 tag 和 Release 不动。

## 本次变更

- 按 `signature-map.md` 修正作者联系方式：`罗之之 · 15071889700`。
- 同步修改 `README.md`、`README.en.md`、`templates/help.html`。
- 版本元数据同步到 `0.1.3`：`pyproject.toml`、`release_notes/__init__.py`、`/health` 断言和导出 manifest 默认值。
- 未修改业务规则、数据库迁移、页面布局、导出格式或测试集。

## 验证

- 本地：`32 passed`，ruff 通过，mypy 通过；同套测试在 Python 3.10.22 通过。
- 提交级 CI：见本次提交的 GitHub Actions 运行记录；tag 后由同一提交构建 GHCR 和 Release 资产。
- 作者路径清单与文件摘要见 `docs/SIGNATURE-AUDIT.md`。

## 产物

- `README.md`、`README.en.md`：作者块统一为 `罗之之` / `Luo Zhizhi` 与 `15071889700`。
- `templates/help.html`：帮助页作者区同步同一号码。
- 业务产物格式、种子数据、示例导出和数据库结构不变。

## 已知边界

- 本地单机版，无登录、角色权限或签名审计。
- 真实模型连接未由开发者 Key 代验；CI 不调用第三方模型。
- 真实用户试用、弱网、手机键盘展开、Safari/旧安卓仍需实测。
