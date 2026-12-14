---
name: website-seo
description: 建立或修正营销网站搜索意图、索引、元数据、站点地图和迁移映射；不承诺排名或自动提交搜索平台。
---

# 实施 SEO

按 [WORKFLOW](../../../docs/WORKFLOW.md) 恢复当前阶段与 status；用户反馈处理后接回未完步骤，按同一规则处理人工分流和每轮下一步。

读取 docs/SEO.md、Brief、页面内容和实际构建配置；已有 docs/site/seo.md 时复用。按 SEO 的身份/分享交付表核对 assets.md，落实 favicon、触屏图标、方形/横版分享图及真实 head 接线；自制资源的必须替换状态引用 content，不因元数据完整自动关闭。检查实际产物和本地图片，公网平台效果单独记录，不能把 favicon 存在当成聊天分享已验证。

为本次路径建立搜索意图与内容映射，然后实现 title、description、语义层级、canonical、分享信息、内部链接和适用结构化数据。帐号、凭据与 DNS 操作可以等到上线授权，但正式公开 HTTPS production origin 仅在生产候选前必须确定并写入 runtime schema 2；缺失时照常完成本地元数据、语义与路由检查；按 docs/LOCAL_ACCEPTANCE 使用准确本地 previewOrigin，所有预览页设置 noindex；仅生成 structure 已 adopt 的系统输出，robots 使用预览策略，omit 项保持缺席。不能形成通过的生产候选或编造可发布 URL。

站点级按 structure.md 实施最终系统输出；多页站若用户跳过选择，默认包含自定义 404、sitemap、robots。核对采用项的行为与不采用项的产物缺席，并检查 404 HTTP 状态、sitemap 精确成员、robots 的正式环境内容和真实域名；robots 只在 sitemap 实际采用时引用它。多语言先读 profile 与 docs/I18N.md，按实际已发布译文核对语言 URL、各语言 canonical 和 hreflang 互引。旧站迁移或改变默认语言/URL 策略时，在写入生产前建立显式路径映射与恢复方案。涉及正式配置按发布授权处理。

验证实际生成 HTML 和对应 HTTP 响应，区分配置正确与爬虫实际收录。生产候选的 canonical、sitemap、robots、分享 URL 与启用分析的 productionOrigins 必须使用同一 production origin；本地报告明确后置这些正式地址与外部接收检查，不向生产发送事件。外部搜索平台操作只在权限和授权具备时执行。输出变更路径、验证范围、待确认域名或未执行平台操作。
