---
name: website-verify
description: 对真实网站执行本地内容、视觉、响应式、交互与构建验收；明确要求上线准备时才执行独立生产候选验收。
---

# 验收实际网站

站点呈现按[画面取证步骤](references/visual-evidence.md)记录。

读取 [VERIFICATION](../../../docs/VERIFICATION.md)、[LOCAL_ACCEPTANCE](../../../docs/LOCAL_ACCEPTANCE.md) 和本次 Brief、profile、structure、content、design、runtime、analytics。按 [WORKFLOW](../../../docs/WORKFLOW.md) 恢复并推进；本地范围不索要生产域名、托管或接收端，也不自动上线。

## 本地检查与证据

1. 明确 contentMode（默认 demo），按 DEMO_CONTENT 核对已知事实、模拟集合、文案/必须处理分类和有效点名例外。对照 assets 与实际资源来源检查自制 Logo/icon 及衍生分享图是否全部登记，不能只依赖占位词扫描。Demo 允许登记的替换项开放；正式内容不允许无适用例外的未处理模拟项。两种模式都拒绝施工说明、空壳、坏链接与假业务成功。
2. 对照 PAGE_BLUEPRINTS 和 structure 检查每个栏目 × 语言的正文、必备/条件区块、列表/详情、元信息、入口与分页。blockCoverage 定位全部计划区块；再按 minimum/layoutRule 填写 block-review.json 的实际片段、桌面/窄屏观察及计划差异并绑定证据，不能用锚点统计代替内容完成；默认样本量以 DEMO_CONTENT 为准，短文/共享图不构成缺陷，边界状态用隔离夹具。
3. 先按 WORKFLOW 读取已保存的长期/本次检查方式；默认用内置浏览器，首次未选择才统一询问，不逐块重问。按 DESIGN_STANDARDS 的实际浏览器矩阵和 VISUAL_DECISIONS 的观察方法复核；检查 design 中的构成、关键词落点、参数和修正记录。命中组件按 COMPONENT_LIBRARY 的 checklist 执行 Required 和适用 Conditional，并入原证据。截图证明视觉、操作证明行为，不能用无溢出或脚本通过代替视觉质量。
4. 按 LOCAL_ACCEPTANCE schema 3 检查导航、资源、SEO、系统输出、本地统计隔离、性能和真实构建。形成新产物时按 BUILD_ARTIFACTS 保留旧输出、从空目录生成；身份一致的现有产物可只读检查。真实外部接入只有当前范围具备测试端时才验证，否则如实后置；本地必要行为不能改后置。
5. 冻结前先更新 status。在站点根执行 `python -X utf8 -B scripts/block_review.py --draft <报告 ID> --preview-origin <实际本地地址>`，将输出保存为新的 `release/<报告 ID>/manifest.json`。按实际产物核对页面、区块和锚点，再用 `--scaffold <报告路径>` 生成区块复核草稿。两份草稿均为未检查状态。按 LOCAL_ACCEPTANCE 填写实际结果并绑定每项检查独占的非空证据。源、产物或证据改变后复查并重新绑定。
6. 按 [从实测记录整理证据](../../../docs/LOCAL_ACCEPTANCE.md#从实测记录整理证据) 拆分原始记录，逐项填写具体观察。先把截图绑定到 visual-design，再让每个区块引用这两种视口的已绑定路径。最后把填写完的 `block-review.json` 绑定到 page-coverage。
7. 运行 `python -B scripts/audit_site.py --stage local --candidate release/<report-id>/manifest.json`。检查失败时读取对应的 observation，修复并复测影响范围。按 WORKFLOW 处理受阻项，保留未测和失败状态。

## 收口

按 SITE_VERSION 显示所验网站版本，核对 website-contact 的已选渠道/位置与实际页面，沿用 ANALYTICS 提醒未完成统计接入；用户决定不接入则不列未完成。输出真实预览/启动方式、已验证范围与证据及当前下一步。每轮人工检查批次、反馈续接、最终确认和冻结后的确认记录统一按 WORKFLOW；必检通过后仍请求用户对当前版本/范围的最终确认，收到有效确认才结束本地建站。

请求确认、交付及后续更新都按 DEMO_CONTENT 提醒剩余必须处理类别、数量、所需材料和有效例外。样式结构通过不表示内容真实或可上线；例外保留模拟身份，不自动关闭其他项。

## 明确要求上线准备时

另读 RELEASE、STAGE_AUDIT 和 VERIFICATION 的上线部分，形成 templates/candidate.json 的独立 candidate；保留正式 origin、HTTPS、托管响应与真实接收端要求。local 不能改标签冒充 candidate，也不授权部署。既有内容发布仍走 MAINTENANCE 的范围检查，不扩展旧站升级。
