# 本地网站验收契约

阶段 7 默认执行本地验收，结果只证明已测的本地范围。先按 [验收矩阵](VERIFICATION.md) 实际检查，再整理报告；脚本不代跑构建或浏览器，不判断文案真实性。网站规则、空模板或占位 scaffold 不能当实际网站交付。

## 操作顺序

1. configured、content、implemented 的事实已形成；首版默认完整 Demo，模拟替换事项按 DEMO_CONTENT 登记可开放，其他必改与预览问题关闭。
2. 从空 public（Hugo）或 dist（纯静态）构建/打包，使用 localhost 或 loopback HTTP 服务预览该同一产物；记录真实命令与端口。不要为了验收安装生产服务或请求域名/DNS。
3. 逐页检查内容与布局、栏目覆盖、移动端和真实交互，集中审稿，修复失败项；采集每项独立证据。
4. 先更新 status 的恢复入口，再固定源码、产物与证据字节。用下方命令生成 [本地报告模板](../templates/local-acceptance.json) 的草稿，将输出保存到新的 `release/<report-id>/manifest.json`。把地址换成本次实测的精确 origin。草稿自动绑定源码、输入与产物摘要。它保留 `not-run`，不执行浏览器检查，也不填入成功结论。

       node scripts/block_review.mjs --draft <report-id> --preview-origin http://127.0.0.1:1313

   核对 `pages` 和 `blockCoverage`。单语言首页的区块若有唯一同名 HTML id，草稿会预填锚点。其他路径或锚点留空，按产物补齐。然后按照下方的逐区块检查生成 `block-review.json`，填写实测结果、构建命令、后置原因和各项独立证据。只在实测通过时写入相应的 passed。
5. 执行：

    node scripts/audit_site.mjs --stage local --candidate release/<report-id>/manifest.json

命令的 `--candidate` 在 local 模式只指定报告路径。始终保留草稿的 `schemaVersion: 3`、`kind: "local-acceptance"` 和 `reportId`。审计命令自己的输出版本为 1，不能把它写回报告。失败时先读最后一个失败检查的 `observation`，修复对应问题后重新取证。

- `pages`、`blockCoverage` 和模拟资料的 `artifactPaths` 相对产物目录。例如 `dist/index.html` 在这三处都填 `index.html`。逐个核对浏览器中图片加载成功。
- `evidence[].path` 和区块布局的 `evidence` 相对报告目录。把截图放进当前报告目录并绑定到 `visual-design`，由区块复核引用同一路径。`page-coverage` 单独绑定 `block-review.json`。
- 变更源码、文档、图片或输出后，用新报告 ID 再跑 `--draft`，复测受影响部分。保留未执行状态，直到有对应的实测记录。

### 从实测记录整理证据

一次浏览器运行可以覆盖多项检查。保留原始记录，按 [验收矩阵](VERIFICATION.md) 从中分别提取每项的动作、环境、时间、页面和结果。不同检查使用各自的文件。原始记录缺项时先补测。每项的 `observation` 都要写出针对该检查的具体发现，避免整表重复“已核对”。

| 检查 | 应保留的观测 |
| --- | --- |
| navigation / accessibility | 分别保存点击目标、菜单开合及返回路径，和按键顺序、焦点位置、隐藏状态及可访问名称 |
| responsive / visual-design | 前者记录实际视口和溢出尺寸。后者绑定真实桌面、窄屏截图与构图观察。区块复核中的两处布局分别说明该区块在对应画面如何排布 |
| page-coverage | 在报告目录放置填完的 `block-review.json`，把这个文件自身加入本项的 `evidence`。它的布局字段直接引用 visual-design 已绑定的截图路径，无需再绑定一遍截图 |
| performance / build | 前者保留加载时序、资源、偏移和交互记录。后者保留空输出、命令、退出码与实际文件清单 |

每个 `evidence` 元素写入报告目录内的相对 `path` 和对应字节的 `sha256`。使用正斜杠，路径不能含 `..`。可在报告目录使用 Node.js 对已保存的文件取值，将末尾文件名换成对应证据路径。

    node -e "const path=process.argv[1],sha256=require('node:crypto').createHash('sha256').update(require('node:fs').readFileSync(path)).digest('hex');console.log(JSON.stringify({path,sha256}))" block-review.json

先保存证据，再计算摘要。逐一填写四个 `deferred[].reason` 的实际原因，在 `remainingRisks` 点名仍需替换的内容和未覆盖的环境。最后保存报告并执行 local 审计。证据修改后须复查并重新绑定。自动化试跑要注明测试输入来源，不能代用户填写确认记录。

## 用户最终确认

local 脚本的 passed 只表示报告及检查声明满足契约，不表示用户已接受当前网站。必要检查齐全后仍按 WORKFLOW 与标准问答展示当前版本/范围，明确请求最终验收确认或修改；确认后才能宣布约定范围的建站验收完成。已有对同版本、同范围的明确确认复用。该确认不代替缺失检查、不授权上线，不新增或手改 manifest 字段；按 WORKFLOW 在独立 release/acceptance-confirmations/ 中记录并绑定当前报告及产物，避免更改已冻结源码/证据。恢复时同时核对这份事实，不能单凭脚本通过自动收口。

## 工具受阻与人工结果

浏览器检查默认内置，按 [检查方式](WORKFLOW.md#检查方式与内置浏览器) 沿用当前项目的长期偏好或本次覆盖，不逐块询问；工具受阻集中处理。人工路径按 VERIFICATION 的“人工验收与真实证据”接收实际操作结果，满足同一检查标准即可采用，不要求随后再由自动化重复一遍。检查方式不改变必检与最终用户确认条件。

报告沿用既有字段：执行方式、操作者、时间、页面/设置、动作和反馈来源写入该项 evidence 文件；environment/observation 如实摘要。不新增 manual-approved 等通过状态，不把人工选择本身当作证据。未执行或失败项仍记录 not-run/failed，草稿报告不是可通过的 local 报告；只有所有必检都实际完成且通过时才将报告及相应检查设为 passed 并运行通过审计。部分通过不能让整个检查 ID 通过。

人工结果未齐全时，继续无依赖工作，必要时先交付开发结果，但在对话正文列当前检查批次、具体入口/操作、预期结果、回复格式和后续衔接，保留第 7 阶段未完成状态；不能只给检查文件链接或“有问题告诉我”。此时不为了通过审计而删必检、填摘要空壳或移入 deferred，也不把“下一步”解释成上线。收到实际结果后从同一恢复点补齐证据、处理问题；更新 status 后再按当前源码与产物重新固定报告，旧证据仅在范围仍有效时复用。

## 报告字段

仅使用模板声明的精确字段，所有 ID、路径、摘要和命令来自实际结果。

| 字段 | 含义 |
| --- | --- |
| schemaVersion / kind | 3 / local-acceptance；旧 schema 1/2 缺少逐块实际验收，须补检查形成新报告，不能只改版本号 |
| contentMode | demo / formal；默认 demo，仅按登记台账处理模拟资料；formal 禁止未替换模拟项 |
| blockCoverage | 每个计划区块 × 语言的 familyId、blockId、language、path、anchor；绑定唯一真实 HTML 锚点，详情可独立映射 |
| reportId / status | ID 等于 release 下报告目录；通过要求 passed |
| source | commit 当前填 null，不要求版本管理；sha256 用 `scripts/audit_records.mjs` 中的 `sha256Source(root, artifact.path)` |
| inputs | siteProfileSha256、analyticsSha256、structureSha256、runtimeSha256 绑定四项当前配置 |
| build | command、environment、exitCode 记录实际构建/打包，成功退出码为 0 |
| artifact | path 为 runtime 指定 public/dist，sha256 用 `scripts/audit_records.mjs` 中的 `sha256Artifact`；没有部署 ID |
| previewOrigin | 精确本地 HTTP/HTTPS origin，如 http://127.0.0.1:1313；不含路径、查询、凭据或尾斜杠 |
| pages | 所选页面族 × 语言到实际产物 HTML 的映射，见下节 |
| checks | id、status、environment、observation、evidence；证据相对当前报告目录并包含 sha256 |
| deferred | production-delivery、deployment、analytics-provider-receipt、external-integrations 的 id/reason；记录后置或实际不适用原因 |
| remainingRisks / note | 实际未覆盖设备、外部依赖等限制，不包含伪造的成功结论 |

本地必检 ID：content、page-coverage、module-components、visual-design、navigation、responsive、accessibility、seo、system-outputs、analytics、performance、build。多语言增加 multilingual。它们必须 passed 并有各自非空证据；不允许用 deferred 掩盖必检失败或未执行。

visual-design 的实际证据按 VERIFICATION 的“视觉质量证据”准备：包含所选方向的落实情况、逐页区块与共享组件契约的对应检查、代表桌面/窄屏画面和具体观察/修正/复看结论；响应式证据另覆盖适用宽屏及 1/2/奇数项边界。图像文件和复核记录均纳入该项 evidence 的摘要绑定；不能只写“设计成熟”。脚本不判断审美质量，真实查看仍由执行者完成。

每个 evidence 文件只能由一项检查拥有；manifest 本身不能当自己的证据。摘要绑定输入、源码、产物和证据；之后改文件须重新检查。通过输出明确 releaseEligible=false，不能拿它作为部署许可或生产基线。

## 栏目与真实产物映射

pages 每项包括 familyId、language、path、anchor。familyId 使用 structure 中的十八个内部页面族 ID（十七个可选栏目，加上由站内提交功能自动推导的 submission-result）；language 使用 profile 语言代码；path 是相对 public/dist 的实际 HTML 文件，例如 features/index.html；anchor 为真实区块 id 或 null。

所选页面族及交付语言必须覆盖；omit 栏目不能冒充启用。多个栏目合并同一 HTML 时使用各自真实且不重复的区块锚点，home 可以指整页；不能把所有栏目都登记为首页来规避实现。映射的文件和锚点必须存在；这只是路径检查。page-coverage 的独立证据还须逐项对照 structure 的栏目交付矩阵，说明访客实际读到什么、从哪里进入；只有标题、空组件或待补提示不得通过。博客等多条目栏目仍须在 page-coverage/module-components 证据中列出列表、详情、分类/分页及语言路径的实际检查，单个映射不证明所有组件已实现。

Demo 按 PAGE_BLUEPRINTS 的默认内容量实际显示配图、分页、元信息与所选组件，少项/空态另用隔离夹具。schema 3 同时检查 blockCoverage：所有计划区块与语言必须映射真实 HTML 唯一锚点，不同区块不能共用一个目标；这不替代人工确认正文、图像和内容量。不能仅造空锚点通过。

contentMode=demo 要求唯一 harness-demo-content:v1；只有 simulated 条目关联的 followUpQuestions/mustChange 可保持开放，previewAdjustments 不豁免。源文件与产物路径必须存在；精确登记的 .invalid 邮箱仅可作纯文本。内部施工文案、Lorem ipsum、假链接与其他占位仍扫描。
contentMode=formal 默认要求无 simulated 条目且无开放问题；仅把 readiness 标 resolved 不会取消模拟台账。按 DEMO_CONTENT 登记、用途适用且内容快照有效的用户例外可以保留指定模拟项及其关联替换事项，结论须写含明确保留的模拟内容。生产 candidate 另要求 publication 用途；不能把本地内容确认直接当发布例外。模拟资料不是测试证据，所有必检依然需要实际结果。

## 本地 origin 与后置范围

runtime.productionOrigin 允许 null；不改成 localhost 冒充正式 origin。previewOrigin 仅服务本地资源、路由和系统输出检查。域名未知时不编造正式 canonical 或在线可索引结论；所有预览页设置 noindex；仅对 structure 中 adopt 的 sitemap/robots 生成本地版本，omit 项保持缺席，不因本地检查擅自改变系统输出选择。本地允许精确 previewOrigin 的链接；Demo 联系纯文本例外按台账，其余示例 URL 不作为可用目标。

统计默认关闭；本地检查不能把 productionOrigins 加入 localhost 来强行向生产发送事件。已配置生产统计时，验证本地 origin 隔离；平台是否收到留在 deferred。业务 API、邮件、预约和下载交付的未接入情况在报告中如实列明；Demo 页面提供完整下一界面/弹层而不提供假成功或假链接，开发原因与待补说明不进入前端。用户要求的完整业务能力未完成时，报告说明本地范围，不能称整站业务交付完成。

用户只要求本地时，完成后提供预览与启动方法、文案审稿版本、已测页面/视口、报告、未接入事项和恢复入口。以后明确要求上线，才依据 [发布规则](RELEASE.md) 另做生产候选；local 报告传给 candidate 阶段必须拒绝。

审计器只验证结构、覆盖和证据绑定，不从关键词词数判断审美，不从锚点存在推断内容质量；实际画面与操作必须由 Agent 或已选择的人工路径完成。

Demo 的数量与媒体要求采用 DEMO_CONTENT：13篇短文章和共享图、6篇帮助、3条版本；精简/完善均不自动扩量。按栏目档位检查真实路由、适用的分页、元信息和必备区块；更新日志精简版核对全部记录同页可读、未误启用分页或加载更多，不要求文章长篇化或各自独立插图。

正式内容状态与本地样式结构结论分开说明。按 DEMO_CONTENT 在请求验收、确认后的交付和提供可上传文件包时列清剩余必须处理项及有效例外，后续每轮工作保留简短提醒。remainingRisks/note 和 content 证据引用当次替换/例外范围；机器通过不替代真实用户原话与资料核对。

## 逐区块实际检查文件

page-coverage 的 evidence 必须绑定当前报告目录的 block-review.json（同样有 sha256），不能仅提交路由/锚点统计。字段固定：schemaVersion=1、reviewer、method（browser/user-manual/mixed）、recordedAt、entries。

先填写当前 manifest 的真实 blockCoverage，再运行以下只读命令从当前产物提取候选片段、自动列齐未完成检查项。须实际查看后保留或修改摘录并填写观察。保存到新的 block-review.json，保留已有检查结果。

    node scripts/block_review.mjs --scaffold release/<report-id>/manifest.json

每个 entry 为 familyId、blockId、language、status、criteria、layout、planDeviation。status 只有实际全部完成才填 passed；criteria 按蓝图 minimum 的 id 逐项包含 targets 和 observation；每个 target 为 anchor、quote，锚点必须位于 blockCoverage 指向的区块内，quote 摘自真实正文/图片替代文本/控件文字。observation 说明最低要求逐项如何满足及数量/适用范围，不能只写“通过”。普通段落无需每句加锚点，可引用本区容器并摘录不同片段；不要把证据字段渲染进网站。

layout 精确含 desktop/mobile，各含 evidence、viewport、observation；evidence 引用该报告 visual-design 已绑定的截图或实际人工记录路径，不再在 page-coverage 重复拥有同一文件。观察说明区块实际构图、内容关系、图像用途及窄屏变化。planDeviation 记录与当前设计计划一致的依据或实际调整与理由；改变后同步设计计划。同一整页/模板证据可被多个区块引用，不重复截图。

脚本逐项拒绝缺失检查、未完成状态、伪造的不存在片段、区块外借用正文、隐藏占位、正文仅标题/链接、缺失媒体/控件、未绑定视口证据。它不会判断文案说服力、图像语义或CSS最终可见性，也不会靠字数自动批准。具体最低内容和版式由 PAGE_BLUEPRINTS 管理，必须实际查看；条件/示例数量的真实用户范围例外按原选择记录，不能用模拟资料缺失作为理由。缺陷进入原 previewAdjustments，未修复不通过。

效率：脚手架自动列齐各区块/语言并预填候选位置和片段；相同模板复用画面，已实际核对的同类结果可用脚本批量填写，不手工重复抄写JSON。不能把批量填充误当批量实测，观察仍须覆盖本区最低内容和实际差异。
