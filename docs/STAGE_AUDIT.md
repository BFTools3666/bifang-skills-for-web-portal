# 站点阶段审计

`scripts/validate_harness.mjs` 只检查工程规则和受管文件；它通过不代表网站已经有正文、运行时或候选。下游项目使用 `scripts/audit_site.mjs` 明确请求一个阶段：

```text
node scripts/audit_site.mjs --stage configured
node scripts/audit_site.mjs --stage content
node scripts/audit_site.mjs --stage implemented
node scripts/audit_site.mjs --stage local --candidate release/<report-id>/manifest.json
# 以后明确要求上线准备时才使用：
node scripts/audit_site.mjs --stage candidate --candidate release/<candidate-id>/manifest.json
```

命令只读本地事实，输出一个 JSON 对象。它检查配置和文档的结构，不验证对话中的用户选择来源；不能用通过结果替代标准问答中的技术、页面、档位与视觉方式选择。达到请求阶段时退出 0；正常完成但尚未达到时退出 1；参数解析失败由命令行解析器返回非零。它不执行构建、浏览器、网络、提供方请求或部署，也不判断文案真假、视觉质量、法律结论、搜索排名和真实转化效果。

## 累积阶段

| 请求阶段 | 累积通过条件 |
| --- | --- |
| `configured` | 工程自检通过、kind=project、profile 为 configured、Brief 已从填写模板形成项目事实 |
| `content` | configured；structure.md 与 content.md 已形成；structure 中唯一的 `harness-page-families:v1` 块已为十八个内部页面族确定 `compact`、`complete` 或 `omit`（十七个由栏目选择形成，submission-result 由站内提交功能推导），首页不能省略；唯一的 `harness-system-outputs:v1` 块把每项物化为 `adopt` 或 `omit`；content 中唯一的 `harness-content-readiness:v1` 块含用户真实描述、追问、必须修改和预览调整记录，三个清单均非空 |
| `implemented` | content；design.md、含唯一 `harness-runtime:v2` 机器块的 runtime.md 与所选方式的源码锚点存在；Hugo 有受支持配置入口，纯静态有非空 index.html；分析配置存在受管接入时其清单、脚本与入口必须匹配当前配置，启用分析还要求 conversion.md |
| `local` | implemented；本地报告绑定真实产物、所选栏目/语言/HTML/锚点、Demo/formal 对应内容台账、区块覆盖和独立通过证据；正式 origin 可未知，不授予上线资格，详见 [本地契约](LOCAL_ACCEPTANCE.md) |
| `candidate` | implemented；正式公开 HTTPS origin 已确定且与启用的分析配置一致；内容准备台账没有开放项；候选清单绑定当前输入与产物字节；产物未发现明显 Demo/占位内容；所有检查结束，基础必检项已有通过证据 |

原始填写模板、缺失机器块、`pending` 决定、空内容台账和与 `pageStructure` 不一致的默认包都会失败。内容阶段允许追问、必须修改和预览调整保留 `open`，供后续设计、真实预览和修订继续处理；Demo 只允许模拟台账关联的真实替换项开放，正式内容与生产候选全部关闭。用户调整过任一系统输出时把机器块 `source` 写为 `user`；完全采用当前默认时写 `default`。审计器不从旧 Markdown 表格猜测决定，升级旧站时应盘点后显式物化，避免规则升级反向改变现有网站。

`runtime.md` 必须从受管模板形成，并且只含一个 `harness-runtime:v2` 机器块。块内 `schemaVersion=2`，`method` 必须等于 profile.method；Hugo 的 `artifactPath` 固定为 `public`，纯静态固定为 `dist`。`productionOrigin` 在 implemented 和 local 阶段可以是 `null`，若已填写则必须是无路径、无凭据、非保留或示例主机的公开 HTTPS origin；candidate 阶段必须填写。启用分析时，该值还必须精确出现在 analytics 的 `productionOrigins` 中。实现阶段只解析并核对这些结构事实和方法锚点，没有运行 `runtime.md` 中的命令。runtime 中的环境探测/安装记录不由本脚本执行或验证，工具 version 成功也不等于网站构建通过。实际构建、移动菜单、响应式、多语言、HTTP 404、安全响应头、缓存压缩以及分析网络行为仍由候选验收覆盖。

## 本地报告

local 使用 templates/local-acceptance.json，kind=local-acceptance，报告位于 release/<report-id>/manifest.json；--candidate 参数在此模式只提供报告路径。previewOrigin 为精确本地 origin，不写入正式 productionOrigin。每个所选页面族及语言必须映射真实 HTML/区块；本地必检、外部后置和证据规则以 [LOCAL_ACCEPTANCE](LOCAL_ACCEPTANCE.md) 为准。local 与 candidate 是 implemented 后的两种范围，不能按阶段序号把 local 视为更高或更低的上线资格。local 结果明确 releaseEligible=false，candidate=null；生产 candidate 拒绝 local 报告。

## 候选绑定（仅上线准备）

候选位于 `release/<candidate-id>/manifest.json`，`candidateId` 与目录名相同，`status=passed`。清单顶层、build、artifact、check 及 evidence 对象只接受模板声明的精确字段；`artifact.deploymentId` 只能是 `null` 或非空字符串。`inputs` 保存下列四个当前文件的原始字节 SHA-256：

- `.harness/site-profile.json`
- `.harness/analytics.json`
- `docs/site/structure.md`
- `docs/site/runtime.md`

`artifact.path` 必须与 `runtime.md` 机器块中的 `artifactPath` 完全相同：Hugo 为 `public`，纯静态为 `dist`。该路径是项目内独立网站输出目录，根下必须有 `index.html`。目录摘要按 POSIX 相对路径排序，对每个普通文件依次写入“相对路径 UTF-8、NUL、该文件 SHA-256 的 32 个原始字节、NUL”，再计算整体 SHA-256。可直接调用 `scripts/audit_records.mjs` 中的 `sha256Artifact(path)`，不要手工猜算法。

候选审计还会把 structure 机器块中路径确定的三项决定与真实产物交叉核对：`notFound` 只接受根 `404.html`，或多语言站中以 profile 语言码小写形成的一级目录 `<language>/404.html`；`sitemap` 同样只接受根或这些一级语言目录的 `sitemap.xml`；`robots` 只查根目录 `robots.txt`。资源目录或其他深层目录中的同名文件不算系统输出。`adopt` 必须存在，`omit` 必须缺席。其余系统输出的文件名或数量依项目而变，仍由 `system-outputs` 候选证据证明，审计器不会从自定义实现猜路径。

审计器会扫描候选产物中的可读文本，拒绝明显组织占位名、替换指令、模板 token、Lorem ipsum、示例或保留域名邮箱/URL 和明显占位电话号码，例如 `example@youremail.com`、“测试的公司名称”、`DemoCompany` 或指向 `example.com` 的链接。发现项必须改成已确认的真实内容或从正式产物删除；保留时不能通过。该机械扫描有意避免把“预约演示”“自动化测试”“示例用法”、`examples@acme.com` 等正常语义或合法地址当作占位内容，也不能识别所有虚构事实，所以 `content` 检查仍须提供人工复核证据。

`source.sha256` 必须用 `scripts/audit_records.mjs` 中的 `sha256Source(projectRoot, artifact.path)` 复算当前项目输入。它采用同一目录摘要编码，排除已单独摘要的 artifact、release 证据（含构建备份、基线快照和部署关联）、Git 元数据、根目录的 node_modules、test-results 和 playwright-report；页面源码、样式、脚本、内容与项目事实变化都会使旧候选失效。`source.commit` 为兼容字段，当前流程填 null，不运行 Git 取得提交号；本地字节摘要始终必填。

每项检查包含唯一 `id`、`status`、`environment`、`observation` 与 `evidence`。每个 evidence 项包含候选目录内规范 POSIX 相对 `path` 和当前文件 `sha256`；文件必须非空。证据按物理文件身份唯一，Windows 路径大小写别名和硬链接均视为同一文件；manifest 本身及其任何别名或硬链接不能作为证据，其他检查也不能复用同一物理文件。候选通过只接受 `passed` 或有真实理由的 `not-applicable`；任何 `failed`、`not-run` 都不能通过。`passed` 必须至少引用一个证据。所有候选至少需要 `content`、`navigation`、`responsive`、`accessibility`、`seo`、`system-outputs`、`analytics`、`performance`、`build`、`module-components`、`delivery` 通过；`module-components` 证明采用页面族的精简/完善组件及数据模型符合结构选择，`delivery` 证明 HTTPS、安全响应头、缓存压缩、重定向和预览隔离等上线约束。analytics 关闭时该项证明正式候选没有分析请求，启用时还要证明同意、origin、事件与送达边界。多语言另需 `multilingual`。

审计器完成主体检查后再次读取 manifest、四项输入、artifact、source 与全部 evidence；尾部复读时仍存在的身份或字节差异会使候选失败。它不是文件系统事务，无法证明两次读取之间没有发生“修改后又原样恢复”的 ABA 变化。它验证清单、源码、当前本地字节和独立证据的一致性，不判断截图、日志或观察结论是否真实充分，也不重新执行自报构建命令。候选输入、产物、证据或环境发生实质变化后重新构建、复测并生成新摘要。

对话是否在修改反馈后回到当前未完阶段，按 WORKFLOW 由 Agent 核对；本审计器不读取 status.md 的阶段文字来判定验收通过，也不测试真实 Codex 对话。status.md 仍属于来源摘要，因此候选形成到部署交接之间按 WORKFLOW 固定该索引，当前结论读 manifest；不能修改进度文字后直接沿用旧摘要。

已上线站点的栏目内容更新可按 [维护规范](MAINTENANCE.md) 形成 release/<update-id>/content-update.md。它不属于本脚本的阶段或 manifest schema，不能用 implemented 自检证明发布资格，也不能减掉 candidate 的必检项或把旧证据改成当次通过。当前没有独立内容包机器审计器；真实范围核对、构建、受影响验证与上线复核由 Agent 执行并记录。

## 页面与视觉质量契约

content 额外校验 structure.md 的唯一 harness-page-blocks:v1：siteType 与 profile 一致，全部采用栏目有具体计划，required 与所选 complete 区块完整，conditional 决定与内容一致，顺序可调整。
implemented 额外校验 design.md 的唯一 harness-visual-intent:v1：至少四个不同关键词、各自设计落点、实际用户选择来源、品牌输入状态和出稿方式。
local schema 3 保留 contentMode 与 blockCoverage，并强制绑定逐区块 block-review.json 实物检查，详见 LOCAL_ACCEPTANCE。content.md 的模拟台账用于精确登记，不代替人工核对；正式 candidate 即使 readiness 已关闭仍拒绝未获适用例外的 simulated 条目。按 DEMO_CONTENT 的用户例外必须点名、用途匹配、内容快照有效；审计输出明示保留项，不证明授权原话真实。

local passed 是机器检查结论，不自动结束建站；用户最终验收确认与每步行动提示按 WORKFLOW 执行，确认事实绑定当前 manifest/产物另存。审计器不读取对话、不验证用户意愿，不把用户一句认可当作补齐未执行检查。
