# 最终内容结构

在新站点确定结构后保存为 docs/site/structure.md。它是最终页面和模块顺序的唯一事实，不修改中性模板文件。

- 依据的 Brief、profile 类型与 templateId：
- 相对基础模板的保留、删减、合并或顺序调整及理由：
- 多页完整十七项用户可选栏目表／单页区块与辅助页选项的展示依据（对应对话/原话引用，不以 Agent 读过目录代替）：
- 本次推荐组合（列栏目名称）、用户实际选择及未采用理由：
- 提交结果辅助页的自动派生依据：站内提交功能或无此功能、内外承接方式、路径/语言、状态来源与所用档位；不进入主导航：
- 页面范围与精简/完善档位的用户选择、接受建议或明确委托来源、日期与责任人：

先按 templates/site-setup-form.md 向多页用户展示 docs/PAGE_CATALOG.md 的完整十七项用户可选栏目表与类型推荐，向已明确单页用户展示区块及辅助页选择；再由 Agent 将栏目/区块决定映射到固定十八个页面族，十七项可选栏目中未采用的记 omit；内部 submission-result 不从栏目清单推断，按已确认的真实站内提交功能自动派生。可选栏目按 docs/MODULE_CATALOG.md 选择组件档位；结果辅助页默认 compact，既定业务流程需要完善状态时派生 complete，不另问是否采用或选择档位。每项最终只能是 `compact`、`complete` 或 `omit`；采用项不能省略档位。`pending` 只供填写期间使用，进入实现前必须清零。

把下列机器块中十八个固定 ID 的 `pending` 全部替换为 `compact`、`complete` 或 `omit`。键不可增加、删除或改名；机器块在文件中只保留一个，并与下方两张表一致。

<!-- harness-page-families:v1
{
  "schemaVersion": 1,
  "families": {
    "home": "pending",
    "products-services": "pending",
    "about": "pending",
    "contact": "pending",
    "faq": "pending",
    "careers": "pending",
    "privacy": "pending",
    "terms": "pending",
    "submission-result": "pending",
    "features": "pending",
    "pricing": "pending",
    "articles": "pending",
    "case-studies": "pending",
    "news": "pending",
    "partners": "pending",
    "help-center": "pending",
    "downloads": "pending",
    "changelog": "pending"
  }
}
-->

站内注册、表单、申请、预约、邮件订阅或留资下载等真实提交能力触发结果辅助页；无站内提交、只有外部注册/预约等跳转或普通文件下载时，submission-result 为 omit 且不生成本站结果页。结果由接收端承担，不能以跳转或点击伪造成功。已触发但尚未接通时保留真实未接入状态；后期提交能力变化时同步此记录与实现。结果辅助页不进入主导航，真实状态与验证遵守 docs/CONVERSION.md。

### 基础与治理页面

| 页面族 | 模式 compact / complete / omit | 独立页 / 列表 + 详情 / 并入 | 路径、section ID 与语言范围 | 真实资料与维护责任 | 理由 |
| --- | --- | --- | --- | --- | --- |
| 首页 `home` |  |  |  |  |  |
| 产品或服务 `products-services` |  |  |  |  |  |
| 关于 `about` |  |  |  |  |  |
| 联系 `contact` |  |  |  |  |  |
| FAQ `faq` |  |  |  |  |  |
| 招聘 `careers` |  |  |  |  |  |
| 隐私说明 `privacy` |  |  |  |  |  |
| 条款 `terms` |  |  |  |  |  |
| 提交结果辅助页（自动派生）`submission-result` |  | 结果辅助页，不入主导航 |  | 接收端状态、失败/未知结果与下一步 | 触发的站内提交功能；无则 omit |

### 条件业务页面

| 页面族 | 模式 compact / complete / omit | 独立页 / 列表 + 详情 / 并入 | 路径、section ID 与语言范围 | 真实资料与维护责任 | 理由 |
| --- | --- | --- | --- | --- | --- |
| 功能介绍 `features` |  |  |  |  |  |
| 价格 `pricing` |  |  |  |  |  |
| 博客/文章 `articles` |  |  |  |  |  |
| 案例 `case-studies` |  |  |  |  |  |
| 新闻资讯 `news` |  |  |  |  |  |
| 合作伙伴 `partners` |  |  |  |  |  |
| 帮助中心 `help-center` |  |  |  |  |  |
| 下载 `downloads` |  |  |  |  |  |
| 更新日志 `changelog` |  |  |  |  |  |

采用项即使并入其他页面，也必须实现所选模式的组件和数据模型。首版 Demo 的列表、筛选、分页及关联内容按 PAGE_BLUEPRINTS 用完整模拟内容显示，但不能因此降低档位；`omit` 才表示不实现该页面族。其他项目专属页面写入下方最终路径表，不得向固定机器块添加自定义键。

### 栏目交付矩阵（随实现更新）

每个采用栏目及语言逐项填写；同类多条目可关联完整路由清单。阶段 3 记录计划，阶段 4/6 更新真实内容与实现，阶段 7 对照实际产物复核。栏目名称对用户可读，内部 ID 用于关联既有机器块。

| 栏目 / 语言 | 独立页或合并区块及理由 / 用户来源 | 正文、必要字段与列表/详情范围 | 可发现入口 | 当前产物路径 / 锚点 | 实际内容与组件检查证据 | 未完成项 / 占位台账 ID |
| --- | --- | --- | --- | --- | --- | --- |

精简档位不等于少页面；合并不等于取消职责。只有空标题、待补提示或锚点时仍属未完成。缺资料的占位预览与真实内容交付分开记录，具体按 docs/PAGE_CATALOG.md 的“栏目安排与交付完整性”和 docs/CONTENT_RULES.md 执行。组件夹具通过不能替代正文完成或入口可达。

用户跳过系统输出选择时，多页站直接采用前三项默认，单页站保持不采用；最终决定必须物化，不能永久写“默认”。

把下面机器可读块中的 `pending` 全部替换为 `adopt` 或 `omit`。用户未调整时，`source` 写 `default`；只要调整过任一项就写 `user`。机器块是阶段审计的结构化事实源；下方表格供人阅读，也应同步填写，但审计器不会靠解析 Markdown 表格猜测决定。

<!-- harness-system-outputs:v1
{
  "schemaVersion": 1,
  "source": "pending",
  "outputs": {
    "notFound": "pending",
    "sitemap": "pending",
    "robots": "pending",
    "feed": "pending",
    "search": "pending",
    "pwa": "pending",
    "securityTxt": "pending",
    "adsTxt": "pending",
    "extraErrorPages": "pending"
  }
}
-->

| 系统输出 | 派生默认 | 最终采用 / 不采用 | 语言或索引范围 | 前置条件 / 决定来源 |
| --- | --- | --- | --- | --- |
| 自定义 404 | 多页采用；单页不采用 |  |  |  |
| `sitemap.xml` | 多页采用；单页不采用 |  |  |  |
| `robots.txt` | 多页采用；单页不采用 |  |  |  |
| RSS/Atom | 不采用 |  |  |  |
| 搜索索引 / OpenSearch | 不采用 |  |  |  |
| Web App Manifest / Service Worker | 不采用 |  |  |  |
| `security.txt` | 不采用 |  |  |  |
| `ads.txt` | 不采用 |  |  |  |
| 额外错误页 | 不采用 |  |  |  |

| 页面 ID / 路径 | 所属页面族及模式 | 页面目的 / 语言范围 | 模块 ID 与顺序 | 每个模块的内容要求与无数据行为 | 主要 CTA / 目标 | 素材与事实缺口 | 保留依据 |
| --- | --- | --- | --- | --- | --- | --- | --- |

缺资料按 DEMO_CONTENT 补齐模拟内容，正式内容替换另行处理；不改变用户已选栏目或必备区块。正文/图像/分页与真实阅读入口均须完整。

## 类型与区块计划

按 PAGE_BLUEPRINTS 逐个读取所选类型和栏目，将下面 families 填为所有非 omit 的 ID。
每个 family 值精确包含 focus、conditions、blocks。focus 写本类型该栏目的具体阅读重点；conditions 对全部 conditional 区块用 ID 记录 {"enabled": true/false, "reason": "实际适用依据"}。
blocks 是按计划顺序排列的数组，每项精确包含 id、content、layout、media、mobile；id 来自蓝图，其他字段写本项目具体计划，content 逐项覆盖 minimum 的内容/字段，layout 对应 layoutRule；不能只有栏目名称和链接。required 两档保留，complete 在完善档必备，条件成立的区块必备。Agent 填写，用户不写 JSON。页面专属额外区块放设计构成表，不替代目录必备项。

<!-- harness-page-blocks:v1
{"schemaVersion": 1, "siteType": "", "families": {}}
-->

- 顺序调整及阅读理由：
- 与所选类型重点的对应：
- 列表/详情/分页/各语言的计划路由与实际内容量：
- 实现后的 blockCoverage 对应记录（实际 HTML 与锚点，未实现不冒充已有）：
