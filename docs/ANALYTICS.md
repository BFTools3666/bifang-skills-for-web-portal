# 分析代码与事件埋点

项目分析配置保存在 `.harness/analytics.json`。基础项目默认 `enabled=false`、仅生产环境、提供方为空，因此不会因为创建工程而加载第三方脚本或发送事件。该文件表达期望配置；只有运行时已经接入且网络与提供方都观察成功后，才能称为分析已启用。

## 设计完成后的统计待办

阶段5完成设计或交付第一版预览时，必须把“统计代码/ID与接入安排”加入现有 status 待办，引用 conversion 中的决定；不是新增阶段，也不因材料未给阻塞设计/本地验收。初始 enabled=false 只是技术默认，不能视为用户已拒绝。复用明确的既有选择，不反复询问。

- 根据 profile.defaultLanguage 推荐：不区分大小写的 zh 或 zh-*（简体/繁体中文）推荐百度统计；其他默认语言推荐 Google Analytics 4。只看默认语言，不看本轮聊天语言或浏览器语言；中英多语言不自动接两套。
- 向用户说明本次推荐并索要相应站点公开统计代码或ID；仍展示百度、Google GA4、自定义、以后补、明确不接入等选择。用户可改选或明确要求组合，不能用语言推断接入授权。
- 用户贴代码时只读取/提取经校验的公开 siteId 或 measurementId，不执行或原样插入任意脚本。不索取密码/API密钥；自定义先确定工具与受审查适配器。当前缺正式 origin 时可记录已收到的公开ID，保持 enabled=false，稍后按既有工具配置。
- 在 docs/site/conversion.md 记录“待选择 / 待提供代码或ID / 待正式环境接入 / 已配置待验证 / 已验证 / 用户决定不接入”、推荐理由、用户决定及来源、下一动作。配置文件仍是运行事实，记录不能冒充接入成功。
- 未定/后补项在设计交付、本地交付及后续恢复时作为未完成接入项简短提醒；已有后补决定不每轮重复索要。明确不接入后从待办关闭，除非用户改变决定不再催促。统计不接入不属于模拟内容的必须替换项，不能以此阻止本地验收或默认强迫上线接入。

提问字段与逐行回复示例见 site-setup-form 的阶段6；真实启用与验证执行下文，不因为拿到代码就声称统计可用。

## 快速配置

两份示例包含 `page_view`（仅 `page_path`）和 `cta_click` 白名单。它们只在用户明确选择接入后使用，不改变新项目默认关闭。保存并安装后，还须按下文连接真实同意选择；页面访问在首次成功同意后由受管层记录。

复制并编辑 [Google Analytics 示例](../templates/analytics.google.example.json) 或 [百度统计示例](../templates/analytics.baidu.example.json)，替换统计 ID 与正式 HTTPS origin 两类占位值后，在下游项目预览和保存：

```text
python -B scripts/configure_analytics.py --config <analytics.json>
python -B scripts/configure_analytics.py --config <analytics.json> --apply
```

第一条零写入预览，第二条只原子更新 `.harness/analytics.json`。启用配置还需填写一个或多个真实的精确 HTTPS `productionOrigins`，例如项目实际拥有的 `https://www.your-real-domain.com`。主机只接受多标签 ASCII DNS 名称或全球可路由 IP；拒绝 localhost、单标签内网名、私网/回环/链路本地/保留 IP、`.local`、`.localhost`、`.test`、`.invalid`、`.example` 以及保留的 `example.com/.net/.org`。也不接受通配符、下划线主机、路径或查询串，默认 `:443` 会规范化后再检查重复。该检查不访问 DNS，不能证明域名存在、归属正确、证书有效或解析目标公开。配置工具不修改页面、不加载脚本、不创建分析帐号，也不表示事件已经送达。用户可以跳过此项、后续再补或始终不接入；跳过时保持默认关闭，不需要提供统计帐号、ID、同意策略或事件配置。

| 提供方 | 配置字段 | 当前规则 |
| --- | --- | --- |
| Google Analytics 4 | `type=google-analytics`、`measurementId=G-...` | 使用 Web 数据流的 Measurement ID；运行时在实际公开页面统一加载一次 |
| 百度统计 | `type=baidu-analytics`、32 位十六进制 `siteId` | 使用目标站点唯一跟踪 ID；运行时采用官方异步代码，不重复安装 |
| 其他分析或埋点 | `type=custom`、稳定 `adapterId` | 先在项目源码中建立、登记并审查本地适配器，再引用 ID；运行时要求同一对象预先实现同步的 `setConsent`、`initialize`、`track`，缺失、抛错、返回 `false` 或返回 Promise 时失败关闭；配置不接收脚本、HTML 或远程 URL |

Google 官方说明 GA4 Web 数据流的 Measurement ID 使用 `G-` 格式，并要求为网站添加 Google tag，见 [Google Analytics 网站接入](https://developers.google.com/analytics/devguides/collection/ga4/web) 与 [Measurement ID](https://support.google.com/analytics/answer/12270356)。百度统计为每个站点生成唯一跟踪代码并建议异步安装，见 [代码获取](https://tongji.baidu.com/web/help/article?id=175) 与 [代码安装说明](https://tongji.baidu.com/web/help/article?id=94&type=0)。实现时重新核对当前官方说明，不在 Harness 中保存第三方脚本副本。

## 加载与同意

- `environments` 固定为 `production`，运行时还要同时精确匹配 `productionOrigins`。形成候选前，`docs/site/runtime.md` schema 2 中的 `productionOrigin` 必须是公开 HTTPS origin，并包含在启用分析的 `productionOrigins` 中；localhost、开发、预览和其他域名均不得请求提供方。测试通过提供方调试方式完成并明确区分流量。
- `loadPolicy=after-consent` 是默认值：采用阻止标签的 basic 模式，访客允许前不下载提供方脚本或发送事件；拒绝时保持不加载，撤回后受管分发层拒绝新事件。Google 接入会排队 consent default/update，并在撤回时更新为 denied 及设置该 Measurement ID 的禁用标记。多提供方启动或同意更新逐项隔离；任一项失败时本地授权回到 false，已接触的提供方尽力更新为 denied/false，并尝试移除已插入的受管脚本节点。脚本清理失败会由 `rollbackIncomplete=true` 暴露，失败节点保留供再次调用 false 时重试。失败后 `startupFailed=true`，同页不再启动或重新授权，须刷新页面。已经发起的网络请求或已下载脚本不能可靠撤销，百度也没有可由通用层假定的统一撤回 API，因此候选还要实际观察失败和撤回后的网络行为；需要额外 API、存储清除或刷新时由项目接入明确实现。Google 对 basic/advanced 模式及撤回更新的当前说明见 [Consent mode](https://developers.google.com/tag-platform/security/concepts/consent-mode) 与 [网站接入](https://developers.google.com/tag-platform/security/guides/consent)。
- `immediate-approved` 只表示项目已根据真实数据处理、受众和适用要求批准立即加载；批准来源、告知、保存和撤回方式写入 `docs/site/conversion.md`。配置工具不作法律结论。
- 每个提供方在页面中只加载一次。单站配置中 Google 最多一个 Measurement ID，百度最多一个 siteId；第二个同类实例即使 ID 不同也会在规范化时被拒绝，预览/保存均保留已有配置，不静默选取首个。Google、百度和不同 adapterId 的 custom 可以组合启用；相同 custom adapterId 也不能重复。各自事件语义与去重必须可观察，不能把同一次交互误报成多次业务结果。
- Tracking ID 通常是公开站点标识，不等于帐号凭据。API 密钥、服务帐号和管理令牌仍不得放入公开配置或前端资源。

## 事件契约

`events` 是允许发送的事件与参数白名单。当前目录只接受 `page_view`、`cta_click`、`form_start`、`lead_accepted`、`download_start` 及各自受限字段；以后新增语义需先扩充契约与测试。页面通过一个提供方中立的分发层触发事件，再由已启用适配器转换；页面组件不能散落复制第三方调用。

姓名、邮箱、手机号、地址、自由文本、完整查询串或可能包含这些数据的完整 URL 不进入事件。普通参数值限定为 1–64 位 ASCII 稳定标识，只含字母、数字、下划线或连字符；`language` 使用受限语言标签。`page_path` 必须以单个 `/` 开头，只含 ASCII 字母、数字、`._~-` 与路径分隔符，不接受 `//`、反斜线、控制字符、`@`、query 或 fragment；包含百度时，`page_view` 每次调用都必须传入该字段，再映射为 `_trackPageview`。工具会拒绝一组明显的敏感字段名和对象值，但机械检查不能证明数据安全；实际取值、路径语义和第三方自动采集仍需检查。`cta_click` 只能表示点击，`lead_accepted` 需要接收端成功事实，不能把点击冒充成交或线索。

此白名单是 `HarnessAnalytics.track` 的本地分发契约，不是对第三方全局对象的沙箱。同页代码仍可能直接调用 `gtag` 或 `_hmt`，提供方帐号也可能启用自动测量。项目不得散落直接调用；候选用网络记录核对实际事件集合。Google Enhanced Measurement 可自动发送滚动、站外点击、站内搜索、视频、下载和表单等事件，只有与本项目明确事件范围相符时才保留，否则在数据流设置中关闭对应项目，见 [Enhanced Measurement](https://support.google.com/analytics/answer/9216061)。

## 实现与验证

保存配置后，明确一个或多个实际共享 HTML 入口，再预览和安装受管加载器：

```text
python -B scripts/integrate_analytics.py --entry <shared-html-entry>
python -B scripts/integrate_analytics.py --entry <shared-html-entry> --apply
```

`--entry` 可重复。Hugo 入口必须是 `layouts/` 下的共享 HTML 模板，脚本放到 `static/harness/analytics.js` 并通过 Hugo `relURL` 引用；纯静态必须显式列全当前公开源码 HTML，脚本放到 `assets/harness/analytics.js`，嵌套页面使用相对引用。工具只插入或更新一对受管标记，标记外字节保持不变；冲突、残缺、位于外层注释/`template`/`noscript` 等不可执行上下文的标记失败关闭。接入清单写入 `.harness/analytics-integration.json`，绑定当前 analytics 原字节摘要、建站方式、全部入口和受管脚本。配置变化后清单变为 stale，重新预览并应用才恢复 current。

纯静态覆盖检查同时查未登记标记和未接入的新页面：新增页面没有 marker 也会使 `inspect_integration` 失效，不能把旧清单的 current 当作新页面已覆盖。公开源码扫描排除根目录的 `docs/`、`templates/`、`examples/`、`scripts/`、`tests/`、`release/`、`public/`、`dist/` 及工程配置、缓存和依赖目录；普通深层网页（例如 `en/docs/article.html`）仍检查，任意深度的 Git、Harness 配置、虚拟环境与 node_modules 不纳入。工程目录不能作为显式静态入口；部署也必须按真实公开来源打包，不能把这些排除目录误当成已覆盖页面。

复制已接入文章后，检查先报告新页未登记。把当前全部公开 HTML（包括新页）显式列入 `--entry`，预览会仅对与既有受管块精确匹配的复制标记安全重登记，并按新位置修正脚本相对路径；篡改或陌生标记不能借登记覆盖。实际删除/移动的旧页面可以从目标清单撤销；仍存在的旧页面不得漏列。工具返回 `adoptedCopiedEntries` 和 `removedEntries` 供核对，仍不自动决定公开页面范围。

在已采用栏目新增条目时，只扩充/撤销这些机械入口登记与相对引用，且统计配置、运行时脚本和实际策略均未改变，可以随内容更新按 [维护规范](MAINTENANCE.md) 检查新页面的同意与一次页面访问；不能省略真实覆盖核对。统计策略、加载器行为或脚本版本升级属于网站修改，不能借内容更新路线跳过适用的完整候选检查。

生成脚本暴露提供方中立 API：同意界面调用 `window.HarnessAnalytics.setConsent(true|false)`；页面按白名单调用 `window.HarnessAnalytics.track(name, parameters)`；`status()` 报告本地门禁、是否已启动、`startupFailed`、`rollbackIncomplete` 和 `providerError`。`setConsent=false` 表示本次启动或状态同步没有完整成功；`track` 会一次读取并冻结通过值域检查的参数快照，各提供方得到与调用方后续修改隔离的值。`track=true` 只表示至少一个本地适配器同步接受了分发，不证明网络或提供方接收。Google 与百度仍关闭提供方默认 page view，由受管层按下述首次同意和导航规则发送已批准的 `page_view`，避免默认统计与手动统计叠加。Google 的 Enhanced Measurement 仍可能按帐号设置独立产生事件；使用受管页面访问时须关闭数据流中基于浏览器历史变化的自动 page view，并核对其他自动事件，不能仅靠 `send_page_view=false` 防止重复，见 [Google page view 说明](https://developers.google.com/analytics/devguides/collection/ga4/views)。

自定义适配器必须在加载器执行前由项目代码登记到 `window.HarnessAnalyticsAdapters[adapterId]`，并实现同步的 `setConsent`、`initialize`、`track`；返回 `false` 表示失败，声明为 `async`、generator 或 async generator 的方法会在调用前拒绝，其他返回 Promise/thenable 的方法也会失败关闭。普通函数可能先执行代码再返回 Promise，运行时只能在调用后识别这个返回值，无法撤销此前副作用；因此 custom adapter 属于必须审查的项目可信代码，候选还要验证它没有异步或提前发出的网络行为。运行时捕获首次通过检查的同一对象，注册表后来被替换不会改变撤回对象。适配器导入本身不得发请求，并须在撤回后停止自己的后台行为。页面已有 `gtag/dataLayer`、`_hmt` 或缺失 custom adapter 时，受管层拒绝启动并在 `status().providerError` 报本地冲突，避免静默重复追踪。加载器以 `managedVersion`、`configurationId` 和精确自有 API 字段识别同一实例；同名旧对象、额外字段、继承伪装、读取异常或不同配置不会被覆盖，并会尽力写入 `window.HarnessAnalyticsConflict`。冲突方若封锁该属性，诊断对象也可能无法建立；候选必须直接核对 `HarnessAnalytics` 的精确自有字段、`managedVersion` 与 `configurationId`，不能只依赖冲突对象。

加载器只解决本地运行时接线。严格 CSP 项目需要按真实策略补 nonce/hash 与提供方域名；同意界面、选择持久化、隐私告知和 custom adapter 仍是项目实现。多文件安装把 site profile 与 analytics 原字节也作为只读前置条件，在每次写入前和写入后复读，逐文件原子替换并最后写 manifest；极端宿主 I/O 故障或无法原子锁住多个文件时仍可能留下无有效清单的部分安装，命令不会返回 current，`audit_site.py --stage implemented` 也会拒绝这种状态。

验证至少覆盖：未启用时零第三方请求；环境开关；同意前、拒绝、允许、撤回；每个事件一次触发；参数白名单；404 和错误状态是否符合项目决定；网络失败不影响主要内容。使用浏览器网络面板和提供方调试/实时工具核对真实接收，源码存在或配置保存都不算接入成功。

## 页面访问、同意恢复与导航

同时满足 `enabled=true`、正式 origin 精确匹配、允许同意、全部提供方同步启动成功，以及 `events` 允许 `page_view` 和 `page_path` 时，运行时在每个新文档第一次成功启动后自动尝试记录一次当前 `location.pathname`。`after-consent` 等待项目同意组件调用 `setConsent(true)`；`immediate-approved` 在加载器执行时启动。首次拒绝不加载或排队，已有允许选择也必须由项目自己的同意组件在受管脚本执行后恢复；加载器不擅自读写 Cookie/localStorage，不新增持久授权。多页站每次文档导航重新应用该规则，不能在新文档忘记恢复同意。

首屏自动记录与手动调用共用白名单、值域和提供方分发。Google 映射为 `page_view`，百度映射为 `_trackPageview`，custom 仍接收中立的 `page_view` 与白名单参数。重复 `setConsent(true)`、同一文档重复加载相同脚本，以及连续相同 `page_path` 的调用不会增加页面访问；被去重的 `track` 调用返回 `false`，只表示本次没有再次分发；重复允许同意仍返回原有成功结果。一个文档里 A → B → A 的真实导航可分别计数，不把曾经访问过的路径永久排除。撤回后停止受管事件，不缓存拒绝期间的路径；再次允许不会补发首屏或拒绝期间的浏览。

加载器不监听 history/hash，也不自动把区块、查询参数变化或弹窗当成新页面。使用站内无刷新导航时，在真实导航完成且本地同意有效后显式调用已有 API，并由路由层把页面映射为已审核的稳定路径：

```javascript
window.HarnessAnalytics.track("page_view", { page_path: "/articles/approved-slug/" });
```

不要再为常规多页首屏重复手动上报；需要额外语言/内容字段时，先明确项目的事件设计，避免用第二次相同路径调用试图补写首次事件。只允许 `page_view` 而未允许 `page_path` 的旧 Google 配置保持手动分发兼容，不会自动加入未批准字段；百度仍要求 `page_path`。

自动路径只读取 `pathname` 并使用原事件值域校验，不读取、解码或拼接 `href`、query、hash、标题、来源 URL；不合法路径直接跳过，不转换成另一个页面访问。Google 的配置和受管事件显式设置 `page_location` 为正式 origin 加安全路径，`page_referrer` 和 `page_title` 为空，以避免 SDK 默认回填完整 URL、来源或动态标题；不合规当前路径时配置仅使用 origin 根路径，但不会因此产生自动 page view。这会放弃这些字段的原始归因/标题数据；需要保留时必须先定义安全口径再扩展接入，不能直接透传。依据见 [Google 配置字段](https://developers.google.com/analytics/devguides/collection/ga4/reference/config)。百度 `_trackPageview` 只接收已校验相对路径，依据见 [百度 page view API](https://tongji.baidu.com/web/help/article?id=235&type=0)。

路径语法合法不等于业务数据安全：路径中仍可能含账号、订单号或其他个人信息；此类站点不可直接采用自动页面访问示例，须先明确安全页面标识及项目接入策略。上述行为只约束受管调用参数，不能证明 Google/百度 SDK 自身、帐号功能或其他页面代码不再读取浏览器 URL、来源、存储等信息；尤其百度提供方附带字段没有被通用层沙箱化。候选仍须真实查看网络和提供方调试结果，既检查一次触发，也检查 URL/来源中没有不应采集的数据。离线队列测试与 `track=true` 都不能替代这一步。

## 旧项目迁移

升级到含自动首屏统计的加载器时，先核对现有事件白名单与手动首屏代码。已允许 `page_view/page_path` 的项目会采用新首屏行为；删除或调整重复的首屏调用，并验证原有语言/内容字段的口径。配置文件未变也须重新运行接入工具生成当前脚本；同页混入新旧加载器会报告配置身份冲突，不能覆盖旧对象后继续统计，应统一产物并刷新。该脚本行为升级按网站修改验收，不能包装成机械入口登记。

0.6.0 前的项目要先完成工程层升级并盘点现有页面、模板、标签管理器和部署注入中的追踪。确认没有既有追踪时，可以用当前配置工具预览并创建缺失的默认关闭文件；已有追踪时，先按真实提供方、正式 origin、同意策略和事件建立匹配配置，不能用默认关闭掩盖已在运行的代码。0.7.0 新增受管接入清单；已有自写或标签管理器接入不得直接覆盖，应先决定继续按项目代码维护，还是在明确入口迁移并验证没有重复追踪。0.8.0 的 runtime v2 新增单一 `productionOrigin` 候选事实；启用分析时，它必须与已有配置的一个 `productionOrigins` 精确一致，不能自动选取或猜测。配置文件、受管标记或现状无法确认时停止覆盖并保留差异。系统输出和页面族的新默认也不反向改写旧站 structure.md。
