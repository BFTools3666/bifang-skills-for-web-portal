---
name: website-initialize
description: 在毕方 Harness 的门户网站成员内使用已创建的站点工程，继续建站和本地验收。
---

# 门户网站成员

当前成员的 `site/` 是站点根。先读 `site/WEBSITE.md`，按其中的路径读取站点内的 Skill、文档、模板与脚本。项目范围、Git 与源码发布由外层 Harness 管理。不要在成员里再次初始化网站。

- 从 `.harness/site-profile.json` 复用选择。用 `website-define` 确认余项后再将草稿配置为 configured。站点 Logo 位于 `assets/logo.png`。以 `package.json` 的 version 为网站版本来源。
- 在站点根执行 `python -B scripts/validate_harness.py` 只检查工程。用 `scripts/audit_site.py --stage` 逐步核验 configured、content、implemented。非 Windows 系统可用 python3。
- 实现后按 `docs/site/runtime.md` 构建到 `dist/`（纯静态）或 `public/`（Hugo）。在 Workspace 运行 `pnpm run dev <成员 ID>` 预览产物，运行 `pnpm run test <成员 ID>` 检查工程。不要对站点源码根启动文件服务。
- 按 `website-verify` 采集浏览器与内容证据。先用 `python -X utf8 -B scripts/block_review.py --draft <报告 ID> --preview-origin <本地地址>` 生成草稿，核对各区块锚点，再用 `--scaffold` 生成区块复核表。填入实测结果后执行 `python -B scripts/audit_site.py --stage local --candidate release/<报告 ID>/manifest.json`。技术检查、用户确认和授权上线分别记录。
