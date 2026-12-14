# 规则归属与按需读取

这是维护与查找索引，不增加建站阶段。先读命中 Skill，再读下面与当前任务相关的唯一规则来源；不一次加载全部文档。用户已确认的事实与当前指令优先，发现规范冲突先在归属文档修正，不能静默采用较宽松的版本。

| 事项 | 唯一主规则 | 其他文件的职责 |
| --- | --- | --- |
| 授权、对外表达、保护用户文件、Git 边界 | [AGENT_POLICY](AGENT_POLICY.md)、[ENGINEERING_RULES](ENGINEERING_RULES.md) 各管策略/工程操作 | AGENTS 只保留入口及关键边界提醒 |
| 阶段、反馈续接、人工分流、下一步、最终确认 | [WORKFLOW](WORKFLOW.md) | Skills 写本任务的输入/动作/结果和接回位置；问答模板只承载面向用户的说法 |
| 初始化提问与目录使用 | website-initialize（仅源中）及[初始化表单](../templates/initialization-form.md) | 源入口只路由；下游没有初始化技能，不能再派生项目 |
| 选型与语言事实 | [WEBSITE_SETUP](WEBSITE_SETUP.md)、[I18N](I18N.md) | profile 为单一配置；Brief 保存用户依据，不复制页面清单 |
| 栏目选择与组件档位 | [PAGE_CATALOG](PAGE_CATALOG.md)、[MODULE_CATALOG](MODULE_CATALOG.md) | 标准问答展示完整栏目；structure 保存最终选择 |
| 类型 × 栏目 × 区块 | [PAGE_BLUEPRINTS](PAGE_BLUEPRINTS.md) 与 contracts/page-blueprints.json、contracts/block-quality.json | structure 实例化，组件只能实现其中一部分，不能缩减必备区块 |
| 文案及模拟资料 | [CONTENT_RULES](CONTENT_RULES.md)、[DEMO_CONTENT](DEMO_CONTENT.md) | content 保存文案/必须处理项、精确模拟范围和例外；对话按规则持续提醒 |
| 视觉输入与风格备选库、设计质量、决策方法 | [VISUAL_BRIEF](VISUAL_BRIEF.md)、[DESIGN_STANDARDS](DESIGN_STANDARDS.md)、[VISUAL_DECISIONS](VISUAL_DECISIONS.md) 各管输入与2组适配＋2组发散选择/标准/方法 | design 只记录本站决定和实际复看结果；布局例子不是第二套规范 |
| 组件行为及接线 | [COMPONENT_LIBRARY](COMPONENT_LIBRARY.md)、[COMPONENT_ADAPTERS](COMPONENT_ADAPTERS.md) | 专项 Skill/checklist 负责选用与实际检查；模板不改变要求 |
| 公开联系方式 | [website-contact](../.agents/skills/website-contact/SKILL.md) | contacts 记录渠道与位置，content 引用同一替换项；表单接入另走 website-connect |
| 统计补齐与接入 | [ANALYTICS](ANALYTICS.md) | 设计结束加入待办，conversion 记选择，analytics 配置保存实际启用事实 |
| 网站版本 | [SITE_VERSION](SITE_VERSION.md) | version 记录唯一来源与历史；预览、验收、交接引用相同版本 |
| 本地与生产检查 | [VERIFICATION](VERIFICATION.md)、[LOCAL_ACCEPTANCE](LOCAL_ACCEPTANCE.md)、[RELEASE](RELEASE.md) | 报告绑定实际产物与证据；WORKFLOW 只管理流程和用户确认 |
| 条目更新与网站改造 | [MAINTENANCE](MAINTENANCE.md) | Skill 分流执行；新站未完成时仍回 WORKFLOW |

初始化技能只在 Harness 源中存在。下游查本表的初始化行仅用于理解边界，不要求查找缺席入口；本索引不授权下游初始化。

维护时先改主规则，再检查调用方是否仍有旧结论；不向每个 Skill 再复制完整段落。关键提醒可短句保留，例如“不漏已选栏目”“缺关键词不能出稿”“本地确认不等于内容可上线”。机器块/schema、原始用户选择、例外范围、证据绑定和独立项目边界不可因去重删减。
