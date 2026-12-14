---
name: website-implement
description: 按已确定内容结构和 Hugo 或纯静态方式实现网站并检查；结构、模板、样式或行为修改用此技能，条目更新另行分流。
---

# 实现网站

按 [WORKFLOW](../../../docs/WORKFLOW.md) 恢复建站位置，反馈处理后接回未完步骤。既有栏目正文/下载版本更新先按 [维护分流](../../../docs/MAINTENANCE.md) 转 website-update-content，不能仅因文件是 HTML 就重做网站。

读取 ENGINEERING_RULES、TECHNICAL_BASELINE 及本次 profile、Brief、structure、content、design；保护已有文件，不检查或配置 Git。

## 开工核对

新站必须有 configured 及技术/语言选择来源；栏目和档位有完整选项展示及采用依据；最小真实描述已提供，资料提供/跳过已明确；design 中品牌询问/复用依据、至少四个已选关键词和可观察落点齐全，choose-first 已选定方向或 draft-first 有委托。详细判断分别以 WEBSITE_SETUP、标准问答、PAGE_BLUEPRINTS、VISUAL_BRIEF 为准。

缺哪项就回对应阶段，不用自填文档或工程自检代替用户选择；已有答案不重问。模拟资料和必须处理项按 DEMO_CONTENT，资料后补不批准删栏目。

## 实现与验证

1. 只读取已选技术路线。Hugo 首次运行按 docs/build_methods/hugo.md 检查兼容环境并在既有授权内补齐；纯静态不安装 Hugo。失败保留进度，不换栈、不把安装成功当网站构建成功。
2. 从 templates/runtime.md 创建/复用唯一 harness-runtime:v2，按 ENGINEERING_RULES 填真实命令、路径与版本；Hugo 输出 public，纯静态 dist，本地 productionOrigin 可为 null。没有编译步骤不虚构构建器。
3. 对照 structure 的栏目交付矩阵、harness-page-families:v1 和 harness-page-blocks:v1，实现全部已选栏目、语言、正文、入口与必备/条件区块；逐项落实 minimum 和 layoutRule；标题组件只承载导语，不能代替场景、机制、案例、条件和精选摘要。锚点或空组件不算完成。按 design 的逐页构成和实际参数实现品牌视觉，首个代表页复核后再扩展。
4. 共享组件按 [组件索引](../../../docs/COMPONENT_LIBRARY.md) 路由导航/列表/下载技能；公开联系方式与渠道位置调用 website-contact；价格、FAQ 用现成模板和 [专项检查](../../../docs/COMPONENT_CHECKS.md)。只迁入所需模板、样式/脚本与本站数据，examples/docs/工程说明不进入公开产物。记录实际 partial/类名/数据位置，不能每页另写一套。
5. 系统输出严格按已物化选择生成，并关闭工具默认生成但用户未采用的输出。SEO 用 website-seo，接收端/统计用 website-connect；分析配置默认关闭，复用设计后统计待办与用户选择，按 ANALYTICS 补代码/ID并接入；后补/不接入不重复询问。没有需要不预装后台、CMS或新框架。
6. 首版按 DEMO_CONTENT 完成成品正文和模拟下一界面，不串联假业务、不创建假包或假成功。正式内容更新不沿用模拟授权；必须处理项、例外与预览问题分别记原台账。
7. 对外预览按 SITE_VERSION 显示网站版本并更新本批变化；只有一批实际变化交付时升号，不因构建/保存反复升级。本站真实构建/预览按 BUILD_ARTIFACTS，相关行为检查与设计复核按 DESIGN_STANDARDS、VERIFICATION 和命中组件清单。局部修改只测影响范围；完整新站仍须完整本地验收，构建不能代替真实操作。
8. 运行 python -B scripts/audit_site.py --stage implemented。它只确认累积事实，不执行网站构建或浏览器；满足条件继续 website-verify，不能仅报“实现通过”结束建站。

工具受阻、人工路径、每轮明确下一步和最终确认均按 WORKFLOW。只有明确上线意图才进入 website-launch，不将本地交付扩展为上线或旧站升级。
