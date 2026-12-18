---
name: website-connect
description: 接入已选择的询盘表单、预约、CRM 或分析事件并验证成功语义；不默认开启追踪或发送真实消息。
---

# 接通转化路径

按 [WORKFLOW](../../../docs/WORKFLOW.md) 恢复当前阶段与 status；用户反馈处理后接回未完步骤，按同一规则处理人工分流和每轮下一步。

读取 docs/CONVERSION.md、docs/ANALYTICS.md、docs/PAGE_CATALOG.md、docs/MODULE_CATALOG.md、Brief、structure.md、`.harness/analytics.json` 与现有接入代码，按 templates/conversion.md 建立 docs/site/conversion.md。

先确定实际接收者、环境、字段、成功语义、重复提交策略与可用授权。接收端缺失时完成页面和协议定义，但把集成状态保持 unconfigured；依赖缺失应报告，不偷偷改为邮件发送或另选付费服务。

表单、统计、Cookie/本地存储或其他数据处理触发隐私与同意页面检查；缺少真实政策事实时保持必须修改状态，不能用模板法律文案冒充已完成。

已确认要实现真实站内注册、表单、申请、预约、邮件订阅或留资下载时，自动补齐结果辅助页，不加入十七项栏目菜单或推荐组合，也不额外询问是否采用。内部十八个页面族 ID 保留，在 structure.md 中为 submission-result 默认派生 compact，既定业务需要完善状态时派生 complete，记录功能、路径、语言、成功证据与下一步；辅助页不进入主导航。没有站内提交时记 omit 且不生成结果页；外部注册/预约/订阅跳转由接收端承担结果，普通下载、电话/邮件链接或 RSS 也不触发本站结果页。已确认的真实回调需要本站承接结果时，按回传契约处理，不能凭跳转或 URL 参数显示成功。后期新增、取消或改接外部提交能力时同步 structure.md、结果页、文案与实现。

未配置接收端时保持真实未接入状态，不采集真实数据、不模拟成功。结果辅助页的成功、失败、处理中/未知与返回/重试按接收证据呈现，直接访问无上下文不能显示成功；生成页面不代表业务接通。

实现服务端校验、超时、失败反馈及重复提交处理。测试成功响应、无效输入、重复点击、未知/失败响应、网络故障及无有效提交上下文直接访问结果页；测试替身只证明本地契约，真实集成验证需要批准的测试接收端证据。

分析默认关闭。按 ANALYTICS 在设计完成后加入统计待办，按默认语言推荐百度或 GA4，并让用户选择/提供公开代码或ID；初始关闭不等于用户拒绝。已有选择直接复用，明确告诉用户可以跳过、以后再补或始终不接入；选择跳过后保持 `.harness/analytics.json` 的关闭状态，不继续追问提供方、ID、同意策略或事件。公开代码/ID已收到但正式域名未定时记录为待接入，继续本地工作。实际启用 Google Analytics、百度统计或已有自定义适配器时，先确认 runtime 的 productionOrigin，再用 `configure_analytics.mjs` 预览/保存包含该 origin 的结构化 ID、真实公开 origins 和事件白名单，然后对明确的共享 HTML 入口运行 `node scripts/integrate_analytics.mjs --entry <path>` 预览，确认变更后加 `--apply`。Hugo 选择 `layouts/` 内共享模板，纯静态逐一列出实际入口；不得用宽泛扫描猜测写入范围。配置不接收任意脚本；custom adapterId 只有在项目中真实登记到 `window.HarnessAnalyticsAdapters`、已审查并记录后才能接入。

把同意界面连接到 `window.HarnessAnalytics.setConsent`，页面只通过 `window.HarnessAnalytics.track` 发送已配置事件。验证未启用和非正式 origin 零请求，以及同意前、拒绝、允许、撤回的行为。通过网络面板和提供方调试/接收端检查脚本只加载一次、事件是否真正到达与去重；配置保存或 integration manifest 存在都不等于提供方接收，不把按钮点击当成交。

涉及生产邮件、预约、订阅或 CRM 写入时，复用已获授权；尚未授权则先完成本地与测试环境结果再请求实际外发许可。输出端到端已验证范围和外部未验证项。

首次本地 Demo 以 docs/DEMO_CONTENT.md规定的完整下一页面/弹层为范围；展示必要字段/选项和校验，不串联完整假业务流程、不发送真实资料或伪造成功。按钮不能仅因接收端未提供而全部禁用；真实接入以后仍执行本文的接收证据要求。此界面范围不授权新建生产账号、支付或真实外发。
