# 组件技能与设计读取入口

本索引把已有规范与可复用实现连接起来，不新增建站阶段、问卷或审批。规则顺序是：用户已确认事实 → 类型/栏目蓝图的内容责任 → 通用品质 → 组件交互 → 品牌视觉。更具体规则只覆盖自身范围；适配器只决定模板语法，不改变这些要求。

## 按任务读取

| 本次任务 | 权威要求 | 实现入口与资源 |
| --- | --- | --- |
| 站点类型、栏目及必备区块 | PAGE_BLUEPRINTS 与区块目录；required 固定、顺序可调 | website-content；只查询已选 family |
| 品牌/构成/排版/响应式 | VISUAL_BRIEF、DESIGN_STANDARDS、[VISUAL_DECISIONS](VISUAL_DECISIONS.md)、LAYOUT_PATTERNS | website-design；先关键词到具体 tokens/构图，再代表页面 |
| 顶栏、移动菜单、语言选择 | RESPONSIVE_RECIPES 导航节；I18N 管语言路径与名称 | [website-navigation](../.agents/skills/website-navigation/SKILL.md) |
| 博客/新闻/帮助等列表 | 对应页面蓝图与 MODULE_CATALOG 的档位 | [website-content-list](../.agents/skills/website-content-list/SKILL.md) |
| 软件/资料下载 | 下载蓝图、类型 focus、RESPONSIVE_RECIPES 下载节 | [website-download](../.agents/skills/website-download/SKILL.md) |
| 公开联系方式 | website-contact 的渠道/位置与用户选择，DEMO_CONTENT 的替换要求 | [website-contact](../.agents/skills/website-contact/SKILL.md)、[记录模板](../templates/contacts.md) |
| 价格与权益 | 定价蓝图、CONTENT_RULES 的已知事实、DEMO_CONTENT 的模拟范围 | 现有内容/设计/实现技能；[价格模板](../templates/components/plain/pricing.html) |
| 所选组件实际检查 | 各技能的专项 checklist＋[价格/FAQ 检查](COMPONENT_CHECKS.md)＋VERIFICATION | website-verify；合并现有证据，不重复建报告 |

专项技能由实际任务触发，不因存在就全读。页面构成先遵守蓝图，再选择积木；不得因为现成模板只含某些区块删掉其余必备区块。Skills 不是新的用户阶段，完成后回到 WORKFLOW 当前步骤；普通内容更新仍走 website-update-content。

## 资源与可运行参考

- [中文参考](../examples/components/index.html)、[英文参考](../examples/components/en-index.html)：13篇图文与独立详情、真实12＋1分页、精简搜索与分类/标签元信息（完善可加筛选）、三套餐/月年周期/权益比较/原生 FAQ、平台下载/安装指引/历史版本/对应版本说明及三个独立下一页面。无远程字体、包依赖或追踪。
- [纯静态片段](../templates/components/plain/navigation.html) 与 templates/components/plain/ 同目录的 content-list、downloads、pricing、faq；[Hugo partial](../templates/components/hugo/navigation.html) 与同目录对应文件。只取命中技术/组件，不整目录复制。
- [接线与字段](COMPONENT_ADAPTERS.md)：数据入口、运行方式、分页范围、资源路径与模拟登记。
- 导航仍只有 assets/website-base/interactions.js 一套状态逻辑；列表使用 assets/components/collection-state.js 与 content-list.js；价格周期使用 pricing.js，FAQ/版本展开使用原生 details；样式在 components.css，仅复用既有 wh tokens。
- [列表边界参考](../examples/components/states.html)：0/1/2/3 条、长标题、无图和四列；默认 Demo 仍为13篇，不为这些边界另写文章。图片加载失败保留标题与中性占位；无 JS 保留全部正文链接。
- 使用已有本地 HTTP 服务器，或在 Harness 根运行 python -B -m http.server 8765 --bind 127.0.0.1，打开 /examples/components/。终端 Ctrl+C 停止。只证明工程参考，不是已创建的网站。

examples、测试、来源清单与讲解文字不进入网站公开产物。只复制采用组件的 HTML/partial、必要样式/脚本与本站内容。小型集合用渐进增强；规模扩大按接线指南换生成器分页，不要求 React、Tailwind、Node 或新后端。

## 视觉落地与效率

先将至少四个已选关键词落成具体版式、密度、字体/颜色角色、媒体和动效约束，复用设计记录。至少两个协调的品牌特征实际出现在代表页；不借组件标准强制同色、同圆角或同一种首页。内容完整与行为稳定是共通要求；外观可以按品牌变化。避免机械使用大空白、连续同构卡片、无目的动效或把所有页面做成后台表格。

样例只生成一套双语短素材，所有文章共享已有插图。源码维护时 scripts/component_examples.py 默认只检查，--refresh 显式重新生成该固定清单；不在每次建站时重新生成示例库。scripts/component_markup.py 可作为纯静态构建渲染起点，已有构建工具可移植同一语义，勿重复引入 Python 构建步骤。

## 来源与维护边界

本次仅借鉴桌面 Harness 的“按任务路由＋组件资产＋状态契约＋检查清单”组织方法，新组件为本工程实现，沿用工程许可；未复制第三方 React/Mantine/Taste 源码，也不安装第三方技能。原桌面参考版本为202610201054，来源方法记录于 SOURCES。

原始模拟文章/插图仍以 assets/demo 为唯一素材源；本目录参考页由它生成，避免双份手写正文漂移。新增自绘/外部素材沿用 assets 记录与来源许可规则。工程文件由 harness_files.py 精确列入下游，初始化不联网、不覆盖已有修改；网站模拟来源由 content 台账登记，来源说明不渲染到访客页面。
