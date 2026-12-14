# 项目事实与记忆

下游初始化后，`docs/site/` 只在事件发生时创建对应文件，不预填业务事实。

| 文件 | 唯一职责 | 触发 |
| --- | --- | --- |
| `.harness/site-profile.json` | draft/configured 状态、类型、模板、结构模式、方式、语言与翻译配置；升级保护 | 基础创建或新站点明确配置 |
| `.harness/analytics.json` | 分析启用意图、正式 origin、提供方与事件白名单；升级保护，默认关闭 | 基础创建或分析选择变化 |
| `.harness/analytics-integration.json` | 受管加载器的配置摘要、建站方式、入口与脚本路径；由接入工具维护 | 运行时安装、入口或分析配置变化 |
| `docs/site/brief.md` | 目标受众、业务目标、范围、主要转化、成功口径与技术/语言选择来源 | 定义或改变目标 |
| `docs/site/structure.md` | 最终页面路径、模块顺序、页面与档位选择来源、系统输出、模板裁剪和对应责任；Brief 仅引用 | 内容结构确定或变化 |
| `docs/site/content.md` | 用户最小描述、追问/修改台账，以及按路径组织的正文、CTA、证据引用 | 编写或修改内容；内容步骤不可跳过 |
| `docs/site/assets.md` | 素材来源、许可、使用位置、替代文本与批准状态 | 引入素材 |
| `docs/site/contacts.md` | 公开渠道、展示位置、用户选择来源及共享数据引用；模拟替换引用content同一事项 | 首次选择联系方式或渠道/位置调整 |
| `docs/site/version.md` | 网站版本唯一来源或其引用、实际交付历史；不混用Harness/下载产品版本 | 第一次可预览稿及后续实际修改交付 |
| `docs/site/design.md` | 品牌色、至少四个已选关键词及其落点、视觉推进方式及用户选择来源、方向、tokens、布局、组件、交互状态与预览调整 | 确定或调整设计 |
| `docs/site/seo.md` | 页面搜索意图、正式 URL、索引/重定向策略 | SEO 或迁移 |
| `docs/site/conversion.md` | 字段、接收契约、事件语义、数据处理、同意与实际集成状态 | 设计结束的统计安排、转化或分析接入 |
| `docs/site/runtime.md` | 实际技术栈、命令与部署配置来源；工具路径/版本、安装来源与校验、环境失败及恢复入口（机器块外） | 首次实际准备工具、实现运行时或真实环境失败恢复 |
| `docs/site/handoff.md` | 内容、账号、域名证书、备份监测与异常响应责任 | 成功上线后的交接或责任变化 |
| `docs/site/status.md` | 当前阶段、已完成证据、反馈影响、未完项、下一动作/执行者、回复与恢复方式、最终验收待确认入口；只作索引 | 新站开始、阶段变化、反馈改变范围/待办、等待用户、重要阻断或交接；候选固定期间按 WORKFLOW 冻结索引并读取 manifest |
| `docs/decisions/YYYYMMDD-title.md` | 难逆转的取舍、原因、影响、替代与恢复条件 | 长期决定 |
| `release/<report-or-candidate-id>/` | local 或 candidate 的独立 manifest、输入/产物摘要、日志和截图，不进入网站公开产物；两种结论不可互换 | 实际构建或验收 |
| release/acceptance-confirmations/<confirmation-id>.md | 用户最终验收原话/来源、日期、范围、对应 manifest 路径/SHA-256 与产物摘要；不改机器通过状态、不进入公开产物 | 必检齐全且收到当前版本的明确最终确认；复用已有同版本确认 |
| release/build-backups/<build-id>/ | 干净构建前保留的旧输出及准备结果，不代表生产身份 | 明确准备交付产物 |
| release/snapshots/<snapshot-id>/ | 保存时的源码、产物、证据与逐文件清单，不覆盖，不冒充验收通过 | 已检查产物在部署前留存 |
| release/snapshot-deployments/<record-id>.json | 真实部署 ID、origin 与既有快照清单摘要的独立关联，不修改快照 | 实际上线复核后 |
| `docs/releases/YYYYMMDD-deployment.md` | 真实上线结果、部署 ID、证据索引与回滚点 | 发布成功或生产事件 |

每项事实标明来源、日期、负责人和确认状态。未知可以保留 `待确认`，但必须在使用该事实的阶段解决；本地验收不依赖的域名/部署事项另记后置，不混入正文必改项，不能把未知当正式文案发布。

普通变更不自动创建计划、日报或 ADR。用户要求持久计划时使用 `docs/site/plan.md`，只保存范围、步骤、状态和完成条件。需要恢复时保留真实文件备份与摘要，不要求 Git；失败证据不改写为通过。

新站续接按 [流程中的中途反馈规则](WORKFLOW.md) 使用已有 status.md，不另建并行进度文件或自动创建持久计划。项目决定与验收结果仍取各自权威事实；不得通过修改状态文字绕过缺失资料、未执行检查或上线授权。

栏目正文与下载元数据取项目实际内容源；handoff 的“内容维护入口”仅记录路径/字段/操作约定，不复制正文。内容更新的准备、验证、授权和部署证据写 release/<update-id>/content-update.md，真实成功后再写简短 docs/releases/ 记录。不为每篇文章新建 Brief/设计/状态/计划文件；未完成建站主线或重要阻断仍按 WORKFLOW 记录恢复点。
