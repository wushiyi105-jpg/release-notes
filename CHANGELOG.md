# 变更记录

## 0.1.9 · 2026-12-03

- 修正 `uv.lock` 中写死的阿里云索引为 PyPI，匹配 CI 的 `UV_DEFAULT_INDEX`；业务行为不变。
- 版本 0.1.9。

## 0.1.8 · 2026-12-03

- 修复 v0.1.7 的 CI 阻塞：测试格式、mypy rowcount 类型、锁文件索引与 pypi 不一致；业务行为不变。
- 版本 0.1.8。

## 0.1.7 · 2026-12-03

- 按 Codex C1–C10 复验整改：工具执行改为显式注入，避免并发任务串线；模型调用前在数据库抢占执行权并预留 attempt，失败调用也计入 8 次预算；恢复、取消、配置指纹和确认页过期校验补齐。
- 复核完成时先落结果再写完成态，任务 ID 派生固定结果 ID，重复恢复不会重复生成复核单；任务页恢复真实产品用语和返回路由，补 1280/768/390/360 截图。
- 版本 0.1.7。

## 0.1.6 · 2026-12-03

- 按 R2 增加可恢复 AI 复核任务：每次模型/工具调用成功即写检查点，进程退出或请求中断后从第一个未完成调用继续，已完成步骤不重复执行；任务支持暂停恢复、取消、幂等键、并发 version 条件写、8 次成功模型调用与 15 分钟预算，配置指纹变化需重新确认。
- 按 R8 在确认页与任务页显示本次请求目的地主机和模型名。
- 版本 0.1.6。

## 0.1.5 · 2026-12-03

- 新增 AI 发版稿复核台：规划（`release_context`/`pending_changes`/`change_context`/`release_basis`，最多 5 步，重复动作/工具失败/非法动作受控）、判断（pydantic 校验 + 领域风险下限 + 引用白名单）、解释（领域事实首条插入，模型不改数字）、生成（可编辑备忘录 + `revision` 乐观锁 + 409 回填 + Markdown 导出）。
- 复核目标为当前发版稿；记录复用旧 `records` 表（kind=`release-review`），新增 `ReviewConflict` 与复核存取方法；本地桩与采集脚本在 `scripts/`，证据在 `assets/evidence/release-notes-v0.1.5-*`。
- 版本元数据同步到 `0.1.5`；业务校验、数据库迁移、种子和导出格式未变。

## 0.1.4 · 2026-12-02

- 设置页 `POST /app/settings` 303 到 `/app/settings?saved=1`，GET 渲染 `role="status"` 的「设置已保存。」；去掉查询串刷新后提示消失，显示名与单位保留。
- 新增 `test_settings_save_banner_and_refresh`，覆盖 303、保存提示、刷新消失和值保留；桌面 1280 与手机 390/DPR 2 共 5 张同提交 Edge 截图，14 项检查全 true。
- 版本元数据同步到 `0.1.4`；业务逻辑、数据库迁移、种子和导出格式未变。

## 0.1.3 · 2026-12-01

- 署名补丁：按 `signature-map.md` 将作者联系方式从 `17382987315` 修正为 `15071889700`，`README.md`、`README.en.md` 和帮助页统一。
- 版本元数据同步到 `0.1.3`；业务逻辑、数据库迁移、导出格式和测试集未变。

## 0.1.2 · 2026-12-01

- 从 v0.1.1 的「采购发版说明 CSV 对齐器」重做为「改动来源 → 分类/兼容核对 → 用户版与维护者版发版稿 → 可追溯导出」工作台。
- 新增 `release_notes/domain/release.py`：CSV 解析、按 `change_id` 合并、分类/影响/兼容规范化、字段校验、统计与阻塞项、双版本 Markdown、两张 CSV、manifest、确定性 ZIP 和 SHA-256。
- 种子库改为两条发版稿：`v0.3.0` draft（14 来源 → 12 改动，合并 2，用户可见 10，兼容 3，待补 1，内部 1，阻塞 1）与 `v0.2.4` confirmed。
- SQLite 新增 `releases`、`changes`、`source_refs`、`release_exports`、`activity_log`、`assistant_drafts` 表；迁移 `0002` 保留旧 `records` 表。
- 工作台改为左侧来源/改动、右侧用户版 sticky 预览；新增版本档案、导入、改动编辑、确认、导出、AI 助手、模型设置、个人、帮助、旧版兼容和 400/404/409 页面。
- 导出 7 个真实文件：用户版、维护者版、changes CSV、source-changes CSV、manifest、固定时间戳 ZIP、SHA256SUMS；同状态两次导出字节一致。
- 兼容提醒单独成块；`compat=breaking` 必须有升级动作，`status=included` 必须有原始说明和用户版说明，否则标 `needs_review` 并拦住确认。
- 用户版排除 `internal` 和 `needs_review`；维护者版保留全量、内部项和阻塞项。
- 重写响应式 CSS：米白/墨绿/铁锈红、纸质卡片、深色导航、1280/768/390/360 四档；修复 import/export 横向溢出和手机端胶囊按钮被拉满的问题。
- 证据脚本改为真实 Chromium 抓 26 张截图、12 条宽度指标和 390×844 8 帧 GIF；真实 409 由旧页面提交触发，不覆盖数据。
- 测试 32 passed、coverage 80.80%、mypy 21 source files 通过、ruff 通过；Python 3.10.22 同套 32 passed。
- 依赖升级到 `cryptography 50.0.2`、`pytest 9.2.0`，`pip-audit` 无已知漏洞。
- 新增 Dockerfile、`.dockerignore` 与 CI：3.10/3.12 矩阵、ruff/mypy/pip-audit/pytest+coverage、空库迁移、种子/doctor、导出断言、Docker health、tag GHCR 与 Release 资产。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标“待确认”；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入“让 AI 帮我填”入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需你用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：发版说明主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：3 条兼容提醒。

