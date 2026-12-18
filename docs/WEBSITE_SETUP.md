# 基础项目与站点配置

站点选型保存在下游 `.harness/site-profile.json`，当前 schemaVersion=3；分析启用意图另存于 `.harness/analytics.json`，当前 schemaVersion=1；实现运行事实写入 `docs/site/runtime.md` 的 `harness-runtime:v2` 机器块，其中 schemaVersion=2。`harness.json` 的 schemaVersion 仍为 1，这些数字属于不同契约。最终页面、路径、模块和系统输出写入 `docs/site/structure.md`。完整流程见 [建站流程](WORKFLOW.md)。

## 两个配置阶段

draft 表示基础项目已创建，可以保留未选字段。默认 siteType=marketing，method、默认语言、多语言选择和内容模板均不猜测；其他类型若用户提前明确则保留。初始化不要求 --profile，有已知选择时可通过可选 draft JSON 携带。

configured 只表示在新站点已完成技术、语言与所用内容模板的选型；页面实现还要完成结构、内容与视觉方式的选择。它不代表正文、运行时、测试、验收或上线已经完成。website-define 按 [标准问答](../templates/site-setup-form.md) 展示选项，取得用户选择、接受建议或明确委托，记录来源后使用 configure_site.mjs 先预览再保存；同一选择不重复询问，推荐不能当成已选。

两种现有方式都采用文件式内容与静态输出。内容维护人员若要求可视化 CMS/后台且不接受文件式维护，profile 保持 draft，并把配置结果报告为 blocked，不得为了通过 configured 而强选 Hugo/纯静态。只有用户接受当前维护方式，或 Harness 已有另一个满足要求并受支持的方式时才继续；本版本没有隐藏的 CMS 选项。

| 字段 | draft | configured |
| --- | --- | --- |
| schemaVersion | 3 | 3 |
| status | draft | configured |
| siteType | 默认 marketing，可明确其他五类之一 | 五类之一；配置命令省略此字段时保留项目已有类型 |
| method | 未选为 null | 必须为 hugo 或 plain-static |
| defaultLanguage | 未选为 null | 支持的语言标签 |
| multilingual | 未选为 null | true 或 false |
| languages | 可为空，已提供则保留 | 含默认语言；单语言一项，多语言至少两项且不重复 |
| urlStrategy | 多语言未选可为 null；单语言派生 single | single / prefix-all / prefix-secondary，必须与语言模式匹配 |
| translationWorkflow | 未选可为 null；单语言派生 not-applicable | 多语言 manual / ai-assisted-reviewed |
| templateId | null，留到新站点确定 | 默认使用所选类型唯一基础模板，不接受跨类型模板 |
| pageStructure | 未选为 null | 根据模板派生，可在新站点调整；营销单页只能 single-page |

语言码使用常用 BCP 47 子集（语言、可选文字、可选地区），例如 zh-CN、en、zh-Hant-TW。校验不等于注册表完整验证，变体、扩展或私用标签需另行扩充。语言细则见 [多语言规范](I18N.md)。

## 当前建站方式

只提供 [Hugo](build_methods/hugo.md) 和 [纯静态 HTML/CSS/JS](build_methods/plain-static.md)。没有“其他框架”或隐藏平台选项，也不预留可绕过验证的 custom 值。以当前站点的更新频率、内容组织和维护需求提出建议并让用户选择；类型或更新频率不会直接指定工具。

## 命令

基础创建从 Harness 源执行：

```text
node scripts/initialize_site.mjs --target <absolute-project-directory> --name <display-name> --slug <ascii-id>
```

加 --apply 才创建。可选 --profile 只接受 draft 资料，不在源中完成业务配置。

进入新站点，根据实际选择准备 JSON（可编辑随附 single 或 multilingual 示例的副本）：

```text
node scripts/configure_site.mjs --profile <chosen-profile.json>
node scripts/configure_site.mjs --profile <chosen-profile.json> --apply
```

配置工具输出字段变化与所选模板路径，只写当前 profile，保护内容和来源基线。传入完整目标配置；唯一的保留规则是省略 siteType 时沿用项目已有类型，避免覆盖提前明确的选择。其他字段不做隐式局部合并，应以现有配置为起点补全。单语言列表为空时从默认语言派生，不要求重复回答。改变已实现站点的类型、技术或 URL 前，先评估页面与迁移影响再执行。

配置预览必须展示派生后的 `pageStructure`。阶段 3 确定页面与组件结构时，若根据真实内容量改变 single-page / multi-page，不能只改 structure.md：先从当前完整 profile 更新 `pageStructure`，再次预览和应用 configure_site.mjs，并重跑 `node scripts/audit_site.mjs --stage configured`；然后再按新结构决定路径、系统输出，并进入阶段 4 准备正文。营销单页不允许改为 multi-page，其他类型也不能让 profile 与实际导航结构分离。

分析配置不是基础创建或站点 configured 状态的门槛。用户可以跳过、以后再补或始终不接入；跳过时保持默认关闭且不继续追问提供方字段。选择后按 [分析与埋点契约](ANALYTICS.md) 使用 `configure_analytics.mjs` 独立预览和保存，再用 `integrate_analytics.mjs` 对明确入口安装受管运行时。配置、运行时接入、浏览器网络行为和提供方接收是四个不同结论。

实现阶段从 [运行时模板](../templates/runtime.md) 建立 `docs/site/runtime.md`。本地实现时 `productionOrigin` 可以暂为 `null`；候选形成前必须替换为用户实际准备公开使用的精确 HTTPS origin，不带路径、查询或片段。购买域名、登录帐号、修改 DNS、签发证书和部署仍属于上线阶段的外部操作，不因记录 origin 获得授权。分析启用时，这个 origin 必须与 `.harness/analytics.json` 的一个精确 `productionOrigins` 一致；分析关闭时仍需要 productionOrigin 来验证 canonical、sitemap、重定向和正式交付策略。

工程文件检查后，使用 [站点阶段审计](STAGE_AUDIT.md) 判断是否真实形成 Brief、内容结构、实现锚点或候选。`validate_harness.mjs` 通过不提升网站阶段。

## 旧版迁移

0.4.0 起采用 schema 3。旧 schema 1/2 不自动重写。工程层升级先预览：保留既有技术、语言与业务资料，再由用户实际意图选择当前五类之一，并确定新模板与结构是否适用。旧 lead-generation、campaign、content、portfolio、custom 等含义不能机械一一映射。

旧项目若采用当前不提供的技术方式，不能静默改成 Hugo/纯静态，须保留原工程层并报告升级不适用，或另行取得真实迁移范围。配置工具不迁移旧 profile schema；升级操作者按已明确选择手工物化合规 profile 后再运行新自检。0.6.0 前的项目还要先盘点既有追踪代码：没有追踪时可物化精确的默认关闭 analytics 配置，已有追踪时按真实提供方、域名、同意和事件现状建档，不能用默认关闭掩盖实际加载。0.7.0 前的 structure 和候选没有当前阶段审计契约；使用 `harness-runtime:v1` 的项目还没有正式 origin 事实。升级时按现状补全为 v2，并在真实 origin 未确定时保留 `productionOrigin=null`，不能自动猜测域名或把旧候选判为通过。升级不得覆盖 profile、analytics、正文、最终结构或本地决定。
