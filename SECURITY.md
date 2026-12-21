# Security Policy / 安全政策

## Supported versions

| Version | Supported |
|---|---|
| v3.0.0 (current) | ✅ |
| v2.3.2 and older | ❌ (kept on the Releases page, no longer maintained) |

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Report privately
through GitHub's "Report a vulnerability" (Security advisories) on this
repository, or contact the maintainer through https://www.laputa.icu.

Include the affected version, reproduction steps, impact, and any suggested fix.
You should receive an acknowledgement within 7 days.

## Scope

LaputaSnap is a local Windows screenshot tool. Captures, annotations and
settings never leave the machine. OCR runs offline through the in-box
`Windows.Media.Ocr` engine. The only outbound request the app makes is the
update check against the public GitHub Releases API of this repository
(`api.github.com`, falling back to `github.com`), which sends no user data.
Issues that require a local attacker who already has code execution on the
machine are generally out of scope.

---

## 中文

### 支持范围

| 版本 | 是否维护 |
|---|---|
| v3.0.0（当前） | ✅ |
| v2.3.2 及更早 | ❌（仍保留在 Releases 页，但不再维护） |

### 报告安全问题

请**不要**开公开 Issue。请通过本仓库 GitHub 的 “Report a vulnerability”（Security
advisories）私密报告，或通过 https://www.laputa.icu 联系维护者。

请在报告中说明受影响版本、复现步骤、影响范围以及建议的修复方式。我们会在 7 天内回复确认。

### 范围说明

LaputaSnap 是本地 Windows 截图工具，截图、标注与设置都不会上传到任何服务器；OCR 通过系统自带的
`Windows.Media.Ocr` 离线完成。软件唯一的外连请求是向本仓库公开的 GitHub Releases API
（`api.github.com`，失败时回退到 `github.com`）查询更新，该请求不携带任何用户数据。
需要本机已被攻陷（已有代码执行权限）才能触发的问题，一般不视为本项目范围内的安全问题。
