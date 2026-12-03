# Release Notes v0.1.5

在发版说明工作台上新增 AI 复核台：规划（受限只读工具、最多 5 步）、判断（pydantic 校验 + 领域风险下限 + 引用白名单）、解释（领域事实作为首条解释点，模型不改数字）、生成（可编辑备忘录 + revision 乐观锁 + 409 回填 + Markdown 导出）。业务规则、种子、迁移和导出格式不变。

## 本次升级

- 复核上下文只发公开业务字段；四工具 `release_context`/`pending_changes`/`change_context`/`release_basis`，首步自动跑上下文工具，处理重复动作、工具失败与非法动作。
- 风险下限：阻断原因非空至少 high，存在兼容提醒至少 medium，其余 none/low；引用限定 `summary`/`metric:<label>`/`change:<key>.<field>`/`tool:<n>`。
- 复核记录复用旧 `records` 表（kind=`release-review`），`revision` 乐观锁；冲突 409 保留输入并回填当前版本。
- 新增复核页与四阶段提示词、本地桩、Playwright 采集脚本与 `test_ai_review.py`。
- master CI run `47000427281`：Python 3.10/3.12 均 37 passed、coverage 80.09%；Docker `/health` 200、`version=0.1.5`。
- tag/Release/证据 ZIP 并入最终批量交付，本轮不打 tag。

## 继承 v0.1.4

在 v0.1.3 的发版说明工作台上，补设置页保存提示、刷新回访与桌面/手机同提交证据；业务规则、种子、迁移和导出格式不变。

## 本次补件

- 设置页 `POST /app/settings` 303 到 `/app/settings?saved=1`。
- 保存成功后页面顶部显示 `role="status"` 的「设置已保存。」；去掉查询串刷新后提示消失，显示名与默认单位保留。
- 新增 `test_settings_save_banner_and_refresh`，覆盖 303、`?saved=1`、`role="status"`、刷新后提示消失和值保留。
- 5 张同提交 Edge 截图：桌面 1280 初始/保存/刷新，手机 390/DPR 2 保存/刷新；桌面和手机均无页面级横向溢出。
- 设置文件与手机页面值一致，截图使用隔离的 `data/ui-v014` 设置文件，不写真实 `data/settings.json`。

## 验证结果

- `uv run pytest -q --cov=release_notes --cov-report=term-missing --cov-fail-under=70 --junitxml=pytest.xml`：33/33，coverage 81.25%。
- `uv run ruff check .`：通过。
- `uv run mypy release_notes`：21 个源文件，0 问题。
- 空库 `alembic upgrade head`：`0001→0002`；种子 18，`v0.3.0` draft r4，14 来源/12 改动/3 兼容/1 待补/1 阻塞。
- `doctor`：`version=0.1.4 status=ok release=v0.3.0 changes=12 sources=14 compat=3 needs_review=1 blockers=1`。
- `summary`：用户可见 10、兼容 3、待补 1、仅维护者 1；BLOCKER `C-07 缺原始说明或兼容说明`。
- master CI [46706080620](https://github.com/wushiyi105-jpg/release-notes/actions/runs/46706080620)：Python 3.10 / 3.12 均 33/33、0 失败、coverage 81.25%，Docker `/health` 返回 `version=0.1.4`。
- tag CI [46706908522](https://github.com/wushiyi105-jpg/release-notes/actions/runs/46706908522)：Python 3.10 / 3.12 均 33/33、coverage 81.25%，Docker `/health` `version=0.1.4`，Release 资产 job 成功。
- Release 资产：`release-notes-v0.1.4.zip` 3,643,946 bytes、60 entries，SHA-256 `da425212e9152e61c28409219c825b12dd6f54b18650d45a13a5fc6798ad7272`；`release-notes-v0.1.4.sha256` 99 bytes。
- GHCR：`ghcr.io/wushiyi105-jpg/release-notes:0.1.4` digest `sha256:2275bb026d754e7424b9bb1a66a4cd1aa070f405356d85b3fb6ab23fd48fe525`。

## 继承 v0.1.3

- 改动来源 → 分类/兼容核对 → 用户版与维护者版发稿 → 可追溯导出完整工作台。
- 14 来源/12 改动/2 合并/10 可见/3 兼容/1 待补/1 内部/1 阻塞；真实 409、26 张截图、8 帧 GIF。
- 用户版排除内部项和待补项；维护者版保留全量、内部项和阻塞项。
- 导出 7 个真实文件，含用户版、维护者版、两张 CSV、manifest、固定时间戳 ZIP 和 SHA256SUMS。
- 非 root 运行的 Dockerfile、GHCR 镜像、CI 的 Ruff/mypy/pip-audit/pytest+coverage/空库迁移/导出校验。

## 已知边界

- 真实模型连接未由开发者 Key 代验；CI 不调用第三方模型。
- 真实用户试用、弱网、手机键盘展开、Safari/旧安卓仍需实测。
- 本地单机版，无多用户登录、角色权限或签名审计。
- 种子是虚构数据，`example.com` 链接不是真实 PR。
- 截图来自本机 Edge/Playwright，不是 CI 产物。

## 产物

- `assets/shots/21-25*.png`：5 张设置页补件截图。
- `assets/evidence/release-notes-v0.1.4-settings-ui.json`：14 项检查和截图 SHA-256。
- `docs/V0.1.4-VERIFICATION.md`：代码、测试、CI、Release 和证据路径。
- `docs/UI-EVIDENCE.md`：截图、宽度指标与设置页保存回访说明。
