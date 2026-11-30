# v0.3.0 · 维护者发版底稿

- 状态：发版稿 · revision 4
- 来源：14 条原始记录 → 12 条改动（合并 2 条）
- 兼容提醒：3 条；待补：1 条；仅维护者：1 条

| 编号 | 分类 | 影响 | 兼容 | 状态 | 标题 | 来源 |
| --- | --- | --- | --- | --- | --- | --- |
| C-01 | 新功能 | 全体用户 | 无兼容影响 | 已纳入 | 批量筛选后一次导出 | [PR #141](https://example.com/release-notes/PR-141) |
| C-02 | 修复 | 全体用户 | 无兼容影响 | 已纳入 | 修复登录超时后的重复提示 | [PR #142](https://example.com/release-notes/PR-142) / [COMMIT f2a9c31](https://example.com/release-notes/commit/f2a9c31) |
| C-03 | 不兼容变更 | API 调用方 | 需要升级前处理 | 已纳入 | 移除 v1 导出接口 | [PR #143](https://example.com/release-notes/PR-143) |
| C-04 | 不兼容变更 | 自部署用户 | 需要升级前处理 | 已纳入 | 配置键 EXPORT_DIR 更名为 REPORT_DIR | [PR #144](https://example.com/release-notes/PR-144) / [COMMIT e4b7d20](https://example.com/release-notes/commit/e4b7d20) |
| C-05 | 不兼容变更 | 全体用户 | 需要升级前处理 | 已纳入 | CSV 日期列统一为 ISO 8601 | [PR #145](https://example.com/release-notes/PR-145) |
| C-06 | 性能 | 自部署用户 | 无兼容影响 | 已纳入 | 列表查询增加复合索引 | [PR #146](https://example.com/release-notes/PR-146) |
| C-07 | 文档 | 自部署用户 | 无兼容影响 | 待补说明 | 补充 Docker 安装说明 | [PR #147](https://example.com/release-notes/PR-147) |
| C-08 | 维护者改动 | 维护者 | 无兼容影响 | 已纳入 | 升级 Markdown 渲染依赖 | [PR #148](https://example.com/release-notes/PR-148) |
| C-09 | 修复 | 全体用户 | 无兼容影响 | 已纳入 | 空表格导出不再报错 | [PR #149](https://example.com/release-notes/PR-149) |
| C-10 | 新功能 | 全体用户 | 无兼容影响 | 已纳入 | 新增按标签筛选 | [PR #150](https://example.com/release-notes/PR-150) |
| C-11 | 文档 | 维护者 | 无兼容影响 | 已纳入 | 更新贡献指南 | [PR #151](https://example.com/release-notes/PR-151) |
| C-12 | 修复 | 全体用户 | 无兼容影响 | 已纳入 | 修正时间戳时区显示 | [PR #152](https://example.com/release-notes/PR-152) |

## 原始说明

### C-01 · 批量筛选后一次导出

导出入口复用当前筛选参数，保持原分页顺序；空结果仍生成表头。

- PR #141 · lin · 2026-11-20 · https://example.com/release-notes/PR-141

### C-02 · 修复登录超时后的重复提示

超时提示按会话去重，只在首次中断时写入活动记录。

- PR #142 · miao · 2026-11-21 · https://example.com/release-notes/PR-142
- COMMIT f2a9c31 · miao · 2026-11-21 · https://example.com/release-notes/commit/f2a9c31

### C-03 · 移除 v1 导出接口

删除 v1 路由与兼容分支；v2 保留原字段并新增 scope 参数。

兼容提醒：调用 /api/v1/export 的脚本需改用 /api/v2/reports；旧接口在本版移除。

- PR #143 · lin · 2026-11-22 · https://example.com/release-notes/PR-143

### C-04 · 配置键 EXPORT_DIR 更名为 REPORT_DIR

环境变量读取只保留 REPORT_DIR；旧键存在时输出迁移错误而不是静默回退。

兼容提醒：启动前把 .env 中的 EXPORT_DIR 改为 REPORT_DIR；未迁移时启动会给出明确报错。

- PR #144 · miao · 2026-11-23 · https://example.com/release-notes/PR-144
- COMMIT e4b7d20 · miao · 2026-11-23 · https://example.com/release-notes/commit/e4b7d20

### C-05 · CSV 日期列统一为 ISO 8601

CSV 序列化统一 ISO 日期；页面显示仍跟随本机设置。

兼容提醒：依赖 DD/MM/YYYY 的下游脚本需改为 YYYY-MM-DD；仅影响导出文件，不改动库内记录。

- PR #145 · yan · 2026-11-24 · https://example.com/release-notes/PR-145

### C-06 · 列表查询增加复合索引

新增索引 (repo_id, status, updated_at)；迁移只加索引，不改数据。

- PR #146 · lin · 2026-11-25 · https://example.com/release-notes/PR-146

### C-07 · 补充 Docker 安装说明

（缺说明）

- PR #147 · yan · 2026-11-26 · https://example.com/release-notes/PR-147

### C-08 · 升级 Markdown 渲染依赖

依赖从 3.2 升到 3.4；只影响维护者构建，不改用户可见字段。

- PR #148 · miao · 2026-11-27 · https://example.com/release-notes/PR-148

### C-09 · 空表格导出不再报错

CSV 写入前先写表头，空数据不进入行循环。

- PR #149 · lin · 2026-11-28 · https://example.com/release-notes/PR-149

### C-10 · 新增按标签筛选

筛选只改变视图，不改变导出范围；选中项仍以整版为准。

- PR #150 · yan · 2026-11-29 · https://example.com/release-notes/PR-150

### C-11 · 更新贡献指南

新增 uv sync、seed、pytest 三条命令和样例来源说明。

- PR #151 · miao · 2026-11-30 · https://example.com/release-notes/PR-151

### C-12 · 修正时间戳时区显示

页面格式化使用本地时区；导出 JSON 保留带偏移的 ISO 字符串。

- PR #152 · yan · 2026-12-01 · https://example.com/release-notes/PR-152

## 发布前阻塞

- C-07 缺原始说明或兼容说明
