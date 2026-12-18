# 组件接线与输入

只在采用组件时读取。示例完整输入见 [中文数据](../examples/components/data.zh-CN.json) / [英文数据](../examples/components/data.en.json)，字段均是明确数据而非由模板猜测的产品事实。

## 共同契约

| 组件 | 输入与责任 |
| --- | --- |
| navigation | 唯一 id、站名/home、链接 label/href/current、可选 cta、全部已启用 languages 的完整名/语言码/对应页 URL/current、当前缩写及读屏译文。URL 由真实路由提供。 |
| collection | mode（默认compact，仅搜索；complete增加分类/标签筛选）、唯一小写 id、pageSize（Demo12）、columns（3或4）、所有提示译文；items 包含稳定 id、title/summary/category/tags/author/date/href/image/alt。输入先按日期倒序＋id稳定排序。 |
| downloads | label 与 platforms：title/requirement/version/date，组内 actions 的 label/href，detailsLabel/fileInfo/installation。相同平台架构在一组。文档下载另按用途改语义。 |
| pricing | label 与 plans：name/description/price/period/features/actionLabel/href；可选周期、比较与 FAQ 见下文。保留已知免费、币种、税费与周期；缺资料 Demo 才用登记模拟多档。 |
| faq | title、headingLevel（2或3，默认2）、items 的 question/answer 与可选 links（label/href）。原生 details，可单独用于 FAQ 页或嵌入价格页；文字自动转义。 |

所有页面正文和短标签按语言分别提供；不在组件脚本硬编码中文。日期值使用可解析日期，显示格式按目标地区提供 dateLabel。实际封面按真实尺寸调整 width/height；共享插图可用同一比例。Hugo 模板和静态 renderer 都会转义文字，不能加 safeHTML 绕过；URL 只接受可信的 HTTP(S) 或本站路由，不从未校验用户输入取动作地址。

列表组件自带标题，作为博客页唯一短栏目标题使用；独立列表页可将该标题改为h1，不能在组件前重复增加同名页头或“全部文章”标题。

博客精简版不提供分类/标签筛选，但仍显示卡片元信息；缺失的筛选字段不会阻断搜索/分页，旧 URL 的隐藏筛选条件应被清除。封面链接与标题使用同一 href。

栏目与组件显示是两个层次。作者/分类/标签默认显示；用户明确关闭某组件可调整模板，能力仍可恢复。帮助列表可以复用查询逻辑并改为目录/分组版式，不能因模板名相同把所有页面都变成博客卡片。

## 纯静态

从 templates/components/plain/ 选取片段，替换样例内容、所有 URL、当前页与语言事实。原片段的相对链接针对 examples/components，仅用于示范，不可原样发布。已有静态构建工具优先；可直接借用 scripts/component_markup.mjs 的五个纯函数，以本站数据构建完整 HTML。

加载顺序：本站选用的 responsive.css → components.css → 品牌样式；脚本 defer 加载 interactions.js，列表再依次 collection-state.js、content-list.js。价格存在周期切换时加载 pricing.js，FAQ/版本 details 不需要脚本；没有对应组件不加载其脚本。图片与上述文件复制到网站的公开资源目录，所有页面按部署基路径生成正确地址。scripts、examples、docs、输入来源说明和检查文件不公开。

## Hugo

只复制所需 templates/components/hugo/*.html 到本站 layouts/partials/components/，按实际页面调用，例如：

    {{ partial "components/navigation.html" $navigation }}
    {{ partial "components/content-list.html" $collection }}
    {{ partial "components/downloads.html" $downloads }}
    {{ partial "components/pricing.html" $pricing }}
    {{ partial "components/faq.html" $faq }}

价格数据带 faq 时需同时复制 faq.html；价格 partial 会自动调用，不再重复渲染一次。

变量为上表 dict，可由语言数据及 .Pages 转换。Hugo 0.156.0 起使用 [hugo.Data](https://gohugo.io/functions/hugo/data/)，较早版本使用 [site.Data](https://gohugo.io/methods/site/data/)。读取真实 .RelPermalink/.AllTranslations 形成 URL 与语言映射，按本站路由确定当前页。单语言传空或单元素 languages。

资源复制到 static/assets 下；引用使用 relURL 等本站正确 URL helper，字体/素材保持本地。该方案不需要 npm、React 或 Hugo Modules。Hugo 版本与环境仍走已有 hugo.md；复制模板后实际构建并检查输出，源码存在不能证明接线成功。

## 分页与搜索选择

先确定栏目档位是否采用分页。更新日志精简版用时间序列完整渲染记录，不挂 data-wh-collection、不用 .Paginate，也不把 pageSize 设成大数假装关闭分页；需要筛选时采用独立筛选逻辑。完善版才采用下面的分页路线。内置版本数据按 presentationByMode 与 structure 档位接线，正文和条目数量不因档位改变。

内置 JS 用于约200条以内的短列表（工程建议阈值，最终看 HTML 大小与性能）：HTML 包含完整集合，JS增强为分页/搜索；无 JS 展示全部条目，详情链接始终可用。13篇 Demo 是12＋1，三/四列不会拉宽末页单卡。URL 使用 id-q/id-category/id-tag/id-page，保留其余参数，筛选提交回第一页，刷新/后退恢复。查询覆盖标题、摘要和展示元信息，不冒称全文搜索。多个组件必须使用不同 id。

大集合或明确要求静态分页时，Hugo 采用 .Paginate，纯静态按构建器生成独立页；不再对当前分页子集挂 data-wh-collection，否则会产生“只搜索当前页”的错误。搜索若需要覆盖全文，使用完整搜索索引/真实接口并实测。选择分页方式是实现决定，复用用户能力要求，不新增问卷。

静态小集合没有网络加载状态；只有实际引入异步数据才增加 loading/error/retry，并避免失败时显示旧查询结果。原样示例无后端、不传个人数据。

## 价格与下载的扩展输入

价格只有一个已知免费方案时，保持一个方案；不得为了示例三列创造收费。仅在需要多周期时传 periods（至少两个不同 id/label）、defaultPeriod、唯一 id、periodsLabel 与 periodStatus（含 {label}）。每个 plan.prices 必须恰好覆盖所有周期，每项有 period/amount/unit/note。amount 和年付总额由内容数据提供，脚本只切换，不计算折扣。无 JS 显示所有周期；JS 完整检查后才显示原生单选切换，缺数据不能变成无效控件。

comparison 包含 title/featureLabel/rows，行含 label 和 values；每行值的数量必须与 plans 相同，否则生成失败。比较表在窄屏仅区域滚动，保留表头/行头和键盘入口。faq 可嵌入价格数据，结构同上；问题聚焦当前权益、周期、开通/升级与真实限制，不照搬其他产品。

下载可传 installation（title/steps）、resources（label/href）、historyTitle/history（version/date/summary/links）、licenseNote。历史入口展开后对应实际版本说明；链接必须核对，不能所有版本指向当前版本。原生折叠不会隐藏主要下载动作。参数可选只说明组件可组合，不代表页面蓝图的 required 区块可省。

| 页面责任 | 组件可提供 | 仍由本站规划/实现 |
| --- | --- | --- |
| 价格 | 套餐卡、可选周期、权益比较、FAQ | 主张与适用对象、真实费用/许可、转化下一界面、与其他栏目的一致性 |
| 下载 | 平台/架构入口、要求、安装步骤、版本历史、帮助与许可提示 | 产品介绍/示意、真实文件或 Demo 下一界面、失败/替代途径、正式链接核对 |
| 博客等列表 | 13条/分页/搜索/分类/标签/元信息、无图或加载失败兜底 | 页面任务与品牌版式、正文、栏目范围、正式素材与内容批准 |

没有既有历史版本时，不创造真实历史；本地 Demo 可按已授权的模拟范围补齐并登记。示例仅是实现起点，不能代替对应类型 × 栏目蓝图。

## Demo 与正式使用

工程参考中的价格、平台、版本、文章与安装指引均为模拟样本。迁入网站时按 DEMO_CONTENT 集合登记具体来源、语言/产物路径与必须处理项，不能把参考数据变成用户确认事实。Demo 下载指向完整安装指引下一页，未创建假包或模拟下载成功；生产必须换真实下载或核对既有点名例外，例外不批准坏链接和假成功。仅本地样式结构确认后仍提醒替换项。

## 验证与证据

价格/FAQ 执行 [组件检查](COMPONENT_CHECKS.md)，导航、列表与下载分别运行所属 Skill 的 checklist；参考页在 localhost 的结果只是组件证据。本站覆盖品牌样式、路径、内容、语言后必须操作受影响组件，记录实际页与动作。专项结果并入 website-verify 原报告，不另造通过状态或减少本地必检。浏览器受阻沿用人工检查选择。
