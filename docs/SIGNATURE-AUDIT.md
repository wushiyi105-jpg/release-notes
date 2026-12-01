# 署名路径与摘要 · Release Notes v0.1.3

映射来源：`D:\agent-portfolio\signature-map.md`。
本仓署名：罗之之 / Luo Zhizhi，手机号 `15071889700`，GitHub `@wushiyi105-jpg`。

| 路径 | 处理 | SHA-256 |
|---|---|---|
| `README.md` | 作者块改为罗之之 / 15071889700 | `fa9fb21c36510024db5a2f100192094c240ea0ee691010ac66fc1560d1e502ad` |
| `README.en.md` | 作者块改为 Luo Zhizhi / 15071889700 | `20cfa7dcb4e652ba3009e120c276bb9233ef5f3e2339eeb311660990af3d2a8a` |
| `templates/help.html` | 作者与联系区改为 15071889700 | `b711bd19962c7c660a0851ec3fd784dbe7877733563205ba64e47815c0419b22` |
| `pyproject.toml` | 版本 0.1.3；authors 保持罗之之，email 不塞手机号 | `ea125bd8e45e68b8776519054f9c187329b3cd33482a15d5edf217a0265194eb` |
| `release_notes/__init__.py` | 版本 0.1.3 | `1d42cfbbe64de3d84c4a295d717c0dfa0224766a89977c7b662e7288743e4551` |
| `release_notes/domain/release.py` | manifest 默认版本 0.1.3 | `2e90a81f2ee6189ede7255b8357067aa540b32900628f6ff8e075fbeffd9ef32` |

## 渲染响应证据

- 本机 `python -m release_notes web --port 8127` 实跑，`/health` 返回 `{"status":"ok","version":"0.1.3","release":"v0.3.0","changes":12,"needs_review":1}`。
- `/help` 返回 HTTP 200，2,708 bytes；响应正文只出现 `罗之之` 和 `15071889700`，不再出现 `17382987315`。
- 原始响应：`docs/SIGNATURE-HELP-0.1.3.html`，SHA-256 `ba2f179507c5ea80d56274878572580839a3873435f42c6ac17286434b4119ef`。

## 复核命令

```powershell
Select-String -Path README.md,README.en.md,templates\help.html -Pattern '17382987315|15071889700|罗之之|Luo Zhizhi'
Select-String -Path pyproject.toml -Pattern '^version|^authors' -Context 0,1
git diff --check
```

## 说明

- 本次是署名与版本元数据补丁，不改业务逻辑、数据库迁移、页面布局和导出格式。
- v0.1.2 tag 与 Release 保持不动；v0.1.3 从新提交重新构建。
- 页面截图沿用 v0.1.2 的业务证据，因为业务界面与数据未变；作者文字修正由本清单和帮助页 HTTP 响应复核。
