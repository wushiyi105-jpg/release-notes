"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Release Notes",
  "scope": "local",
  "slug": "release-notes",
  "pkg": "release_notes",
  "cn": "发版说明",
  "kicker": "改动来源与用户版说明",
  "headline": "每条改动，都能点回它从哪来。",
  "deck": "导入提交或 PR 清单，分类、合并重复、标兼容变更；用户版与维护者版都保留同一条来源。",
  "action": "生成发版说明",
  "steps": [
    "导入改动",
    "分类与合并",
    "导出双版本说明"
  ],
  "fields": [
    {
      "name": "changes",
      "label": "改动（id,title,kind,compat,pr）",
      "rows": 14
    },
    {
      "name": "version",
      "label": "版本号",
      "rows": 1
    }
  ],
  "sample": {
    "changes": "id,title,kind,compat,pr\nC1,新增导出按钮,feature,no,101\nC2,修复登录超时,bugfix,no,102\nC2,修复登录超时,bugfix,no,102\nC3,删除旧接口,breaking,yes,103\nC4,升级依赖,chore,no,104\nC5,更新文档,doc,no,\nC6,修复空表格,bugfix,no,105\nC7,加缓存,perf,no,106\nC8,改配置名,breaking,yes,107\nC9,补测试,test,no,108\nC10,修正错字,doc,no,109\nC11,新筛选,feature,no,110\nC12,不兼容日期,breaking,yes,111",
    "version": "v0.2.0"
  },
  "theme": {
    "bg": "#f4f4f1",
    "surface": "#ffffff",
    "ink": "#252525",
    "muted": "#6e6e6e",
    "line": "#d7d7d3",
    "accent": "#4b5d8a",
    "accent2": "#b35a2e",
    "radius": "4px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "split"
}
