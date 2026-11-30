# v0.3.0 · 更清楚的导出，更稳妥的升级

- 发布日期：2026-12-05
- 上一版本：v0.2.4
- 来源区间：2026-11-18..2026-12-01

本版共核对 12 条改动，面向用户 10 条，需要升级前处理 3 条。

## 升级前请确认

- **移除 v1 导出接口**：调用 /api/v1/export 的脚本需改用 /api/v2/reports；旧接口在本版移除。
  来源：[PR #143](https://example.com/release-notes/PR-143)
- **配置键 EXPORT_DIR 更名为 REPORT_DIR**：启动前把 .env 中的 EXPORT_DIR 改为 REPORT_DIR；未迁移时启动会给出明确报错。
  来源：[PR #144](https://example.com/release-notes/PR-144) / [COMMIT e4b7d20](https://example.com/release-notes/commit/e4b7d20)
- **CSV 日期列统一为 ISO 8601**：依赖 DD/MM/YYYY 的下游脚本需改为 YYYY-MM-DD；仅影响导出文件，不改动库内记录。
  来源：[PR #145](https://example.com/release-notes/PR-145)

## 不兼容变更

### 移除 v1 导出接口

v1 导出接口已移除。仍在调用 `/api/v1/export` 的脚本需要改用 `/api/v2/reports`。

来源：[PR #143](https://example.com/release-notes/PR-143)

### 配置键 EXPORT_DIR 更名为 REPORT_DIR

配置键 `EXPORT_DIR` 更名为 `REPORT_DIR`，启动前请同步修改 `.env`。

来源：[PR #144](https://example.com/release-notes/PR-144) / [COMMIT e4b7d20](https://example.com/release-notes/commit/e4b7d20)

### CSV 日期列统一为 ISO 8601

导出的日期列统一为 `YYYY-MM-DD`；只影响 CSV，不改动已保存记录。

来源：[PR #145](https://example.com/release-notes/PR-145)

## 新功能

### 批量筛选后一次导出

现在可以先筛选，再一次导出全部结果，不用逐页操作。

来源：[PR #141](https://example.com/release-notes/PR-141)

### 新增按标签筛选

改动列表可以按标签筛选，快速找到修复或兼容项。

来源：[PR #150](https://example.com/release-notes/PR-150)

## 修复

### 修复登录超时后的重复提示

登录超时后只提示一次，返回登录页即可继续；不会再叠加多条相同提示。

来源：[PR #142](https://example.com/release-notes/PR-142) / [COMMIT f2a9c31](https://example.com/release-notes/commit/f2a9c31)

### 空表格导出不再报错

空表格也能正常导出，不再返回 500。

来源：[PR #149](https://example.com/release-notes/PR-149)

### 修正时间戳时区显示

时间戳按本地时区显示，跨时区核对不再差一小时。

来源：[PR #152](https://example.com/release-notes/PR-152)

## 性能

### 列表查询增加复合索引

大列表查询更快，数据量增长后翻页等待更短。

来源：[PR #146](https://example.com/release-notes/PR-146)

## 文档

### 更新贡献指南

贡献指南补充本地启动和样例数据说明。

来源：[PR #151](https://example.com/release-notes/PR-151)
