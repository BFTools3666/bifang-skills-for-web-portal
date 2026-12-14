# 建站 Harness 入口

本根只维护可复用规则、Skills、脚本与模板；具体网站在独立项目实现。先读 harness.json 确认 kind=harness、[Agent 策略](docs/AGENT_POLICY.md)；写入前读 [工程规则](docs/ENGINEERING_RULES.md)，核对实际文件，保护已有修改。当前流程不管理 Git。

用户要求创建网站时，完整读取 website-initialize 及其引用：名称必填、目录可选；名称缺失展示固定两项格式并等待，不能猜名创建。已有空目录可直接使用；非空先确认且不覆盖同名文件。创建成功按技能交接独立目录，不在源继续建站。

只读取命中 Skill 和当前所需引用；主规则归属见 [RULES_INDEX](docs/RULES_INDEX.md)，不同时加载全部设计或技术文档。Harness 自身维护不创建虚假网站 Brief 或验收事实。

## 任务路由

| 任务 | Skill | 事实来源 |
| --- | --- | --- |
| 初始化独立网站 | [website-initialize](.agents/skills/website-initialize/SKILL.md) | [初始化表单](templates/initialization-form.md)、[配置契约](docs/WEBSITE_SETUP.md) |
| 需求与站点配置 | [website-define](.agents/skills/website-define/SKILL.md) | [站点配置表](templates/site-setup-form.md)、[Brief 模板](templates/brief.md) |
| 内容模板、页面选择、结构、正文与素材 | [website-content](.agents/skills/website-content/SKILL.md) | [模板规则](docs/CONTENT_TEMPLATES.md)、[页面目录](docs/PAGE_CATALOG.md)、[模块档位](docs/MODULE_CATALOG.md)、[内容规范](docs/CONTENT_RULES.md) |
| 视觉与响应式设计 | [website-design](.agents/skills/website-design/SKILL.md) | [设计标准](docs/DESIGN_STANDARDS.md) |
| 页面实现、日常修复 | [website-implement](.agents/skills/website-implement/SKILL.md) | [技术基线](docs/TECHNICAL_BASELINE.md) |
| 共享导航、移动菜单、语言入口 | [website-navigation](.agents/skills/website-navigation/SKILL.md) | [组件索引](docs/COMPONENT_LIBRARY.md) |
| 内容列表、筛选与分页 | [website-content-list](.agents/skills/website-content-list/SKILL.md) | [组件接线](docs/COMPONENT_ADAPTERS.md) |
| 软件或资料下载页 | [website-download](.agents/skills/website-download/SKILL.md) | [组件索引](docs/COMPONENT_LIBRARY.md) |
| 索引、元数据、旧站迁移 | [website-seo](.agents/skills/website-seo/SKILL.md) | [SEO 规范](docs/SEO.md) |
| 公开联系方式与展示位置 | [website-contact](.agents/skills/website-contact/SKILL.md) | [联系方式模板](templates/contacts.md)、content/assets 与用户选择 |
| 表单、预约、分析接入 | [website-connect](.agents/skills/website-connect/SKILL.md) | [转化与数据](docs/CONVERSION.md)、[分析与埋点](docs/ANALYTICS.md) |
| 本地验收；明确上线时另验生产候选 | [website-verify](.agents/skills/website-verify/SKILL.md) | [验收矩阵](docs/VERIFICATION.md) |
| 明确上线或回滚 | [website-launch](.agents/skills/website-launch/SKILL.md) | [发布规则](docs/RELEASE.md) |
| 既有栏目发文章、更新下载版本等内容维护 | [website-update-content](.agents/skills/website-update-content/SKILL.md) | [维护与内容更新](docs/MAINTENANCE.md) |
| 数据优化、工程层升级 | [website-maintain](.agents/skills/website-maintain/SKILL.md) | 当前事实与 [记忆规则](docs/MEMORY.md) |

## 必须保留的边界

- 用户事实和已确认选择优先；技术只提供 Hugo/纯静态，默认营销型，统计默认关闭。选择来源按标准问答保存，未定项不能由自填配置冒充确认。
- 多页在对话展示完整十七项栏目及名称推荐；单页展示区块。精简不删栏目，提交结果按实际提交功能派生。[栏目规则](docs/PAGE_CATALOG.md) 与 [蓝图](docs/PAGE_BLUEPRINTS.md) 管全部区块。
- 新站至少有一小段用户真实描述；详细材料可跳过，按 [DEMO_CONTENT](docs/DEMO_CONTENT.md) 完成真实感 Demo、复用短样本和共享图，不制造真实业务成功。
- 视觉先收集可选品牌色与至少四个已选关键词，“直接出”不能跳过关键词；按 [视觉标准](docs/DESIGN_STANDARDS.md) 与决策方法落到实际页面。
- 响应式、贴顶导航、图标菜单与语言下拉按 [组件索引](docs/COMPONENT_LIBRARY.md) 实现和检查；中性模板不是品牌设计完成，工程说明不进入访客页面。
- 文案润色和必须处理内容分开记录；样式确认不等于内容验收。每轮提醒剩余项，正式内容/上线拒绝未处理模拟资料，仅 [Demo 规则](docs/DEMO_CONTENT.md) 中有效点名例外可按用途保留。
- 建站中途反馈处理后继续原流程；每轮给具体下一步；浏览器检查默认内置，首次统一选择后保存长期/本次方式，后续沿用不逐块询问；受阻按 [WORKFLOW](docs/WORKFLOW.md) 集中处理，不自动无限重试。
- 本地必检和当前版本的用户最终确认齐全才收口；上线与交接以后明确要求再启动。初始化交接仍以独立项目打开为边界。
- 既有栏目内容更新与网站改造按 [MAINTENANCE](docs/MAINTENANCE.md) 分流，不为发文章重做问卷。范围检查不冒充整站或生产验收。

## 源验证

运行 python -B scripts/validate_harness.py；脚本行为改变再运行 python -B -m unittest discover -s tests -p "test_*.py"。工程自检只证明文件一致，网站阶段按 STAGE_AUDIT 另验。说明真实变化、检查、未验证范围；不修改历史包或具体网站，除非另有请求。
