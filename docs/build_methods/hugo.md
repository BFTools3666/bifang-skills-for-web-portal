# Hugo 建站路线

仅在 profile.method=hugo 时读取。先读 [语言规范](../I18N.md) 和实际内容范围，不安装其他站点框架替代选择。

## 首次使用与环境补齐

本节是 Hugo 环境准备与失败恢复的唯一操作规则。只用于已选择 Hugo 的独立网站；基础项目初始化、阶段 2 选型和阶段 3—5 的内容/设计讨论不安装 Hugo，也不因缺少 Hugo 拒绝保存配置。首次需要运行 Hugo（通常是阶段 6；换机器后直接构建/验收也适用）时执行下面流程。日常后续直接运行记录的命令，发生工具错误或项目要求变化时再恢复，不每轮检查、安装或升级。

### 1. 查明已有环境

先读 profile.method、已有 runtime.md、实际项目/主题的版本约束和资源处理需求。准备环境时即创建或复用 docs/site/runtime.md；缺失时从 templates/runtime.md 形成，记录真实方法与输出目录，未知正式 origin 保持 null，未执行项明确标注。不能等安装成功才记失败，也不能覆盖已有命令与环境事实。核对宿主操作系统、CPU 架构及执行环境（Windows 原生、WSL、macOS、Linux 不混用二进制）。优先复用本项目已记录的可执行文件，再检查当前命令解析路径；Windows 可用 Get-Command hugo -CommandType Application，macOS/Linux 可用 command -v hugo。只查已知位置与当前 PATH，不扫描整块磁盘。

对找到的实际可执行文件运行 `hugo version`，需要核对能力/环境时运行 `hugo env`；绝对路径按当前 shell 正确引用，不能把别名、同名文件或“已下载”当作可运行证明。命令找不到时先区分确实未安装与已有安装但 PATH 未生效：已知文件可直接通过绝对路径使用，不要求用户重建项目或反复重装。

已有版本满足当前项目约束与能力时直接复用，不因存在更新就升级。版本太旧、架构不符或缺所需能力时先记录具体差距，优先并行安装适用版本而非覆盖其他项目正在使用的全局版本。版本要求来自项目与官方兼容说明，不在 Harness 中固定一个永久“最新版本”。

### 2. 缺失或不兼容时由 Codex 安装

用户已经选择 Hugo 并要求建站时，补齐项目所需的最少本地依赖属于该建站范围。先简短告知检测结果、拟用来源、版本和安装位置，然后在当前权限允许范围内直接执行；不再次让用户选择建站方式，也不把普通安装变成额外建站问卷。已有安装授权直接复用。

优先采用适配宿主的官方预编译包，放入新的用户级版本目录并使用明确路径；例如用户工具缓存内的 website-harness/hugo/<version>/<edition>/<os>-<arch>/。目录由实际宿主确定，保留已有文件，不写入网站 public/dist、正文、主题或 Harness 源；不把下载文件带进网站产物。也可复用宿主已经安装且适用的包管理器。不为安装 Hugo 先安装一套新包管理器或默认从源码编译。

新项目没有版本约束时选择适用的稳定发布并记录确切版本。已有项目先满足项目与主题的版本约束。

[Hugo 0.170.0 起](https://gohugo.io/installation/macos/#editions)取消 extended 和 extended/deploy。普通站点选 standard，已内置 WebP 编码。只有从 Hugo 直接部署到云存储时才需要 deploy，安装该版本不代表获准部署。使用 Sass 的主题需安装 [Dart Sass](https://gohugo.io/functions/css/sass/#dart-sass) 并实际构建。旧主题依赖 LibSass 时先核对语法与构建配置，迁移前保留原有兼容版本。

| 宿主 | 可执行安装路线 | 必须核对 |
| --- | --- | --- |
| Windows | 官方对应 Windows/架构/edition 的预编译包；已有 WinGet 时可用 `winget install -e --id Hugo.Hugo` 安装 standard | 实际包版本、安装范围、退出码、可执行路径；包管理器不满足固定版本或权限要求时使用适用的官方便携包 |
| macOS | 官方对应 macOS/架构的预编译包；已有适用 Homebrew 时可用 `brew install hugo` | Intel/Apple Silicon 与实际解析路径、安装版本及 edition |
| Linux | 官方对应 Linux/架构的预编译包；或实际发行版已有、版本适用的包管理器 | 发行版仓库版本、平台运行库与执行权限；受限包格式的目录访问约束不能靠搬动用户项目规避 |

每次安装读取对应官方文档：[Windows](https://gohugo.io/installation/windows/)、[macOS](https://gohugo.io/installation/macos/)、[Linux](https://gohugo.io/installation/linux/) 与 [官方发布资产](https://github.com/gohugoio/hugo/releases)。从实际发布资产选择匹配文件与版本，不凭记忆拼接下载地址，不使用来源不明的脚本或镜像。按官方提供的校验机制核对下载文件（提供校验和时必须比对），校验失败不执行；没有取得验证结果时不得宣称校验通过。

安装只处理 Hugo 或当前错误证明缺失的必要依赖，不运行全局软件更新、替换兼容全局版本、修改系统安全设置或清理其他工具。优先使用可执行文件的明确路径或当前进程 PATH；需要管理员权限、系统级目录/PATH 变更或覆盖已有全局安装时，先选择可行的用户级方案，否则按实际操作和环境权限机制请求尚缺授权。已有明确授权可复用；明确拒绝不能通过换命令、换源或禁用校验绕过。

### 3. 验证工具，然后验证网站

安装完成后，对实际安装的文件重新运行 `version`，必要时运行 `env`，核对目标版本、架构、edition 和退出结果。PATH 尚未刷新时先用已知绝对路径验证，并把可执行的命令写入 runtime.md；不能在命令实际不可达时声称“以后直接运行 hugo 即可”。

工具可运行后，继续原有页面实现，执行该项目真实的 Hugo 预览与构建命令，核对实际页面和 public 产物。版本命令通过只证明工具可执行，不证明站点已构建、预览可用或通过验收。页面/模板语法错误先修源码，不能反复重装 Hugo；只有错误明确指向工具不兼容或缺依赖时才进入环境恢复。

Go 只在实际使用 Hugo Modules/从源码构建等需要时处理；Git、Node、Dart Sass 和其他资源管线工具也按项目真实使用和官方要求逐个补齐，不为简单 Hugo 站预装整套工具链。

### 4. 失败保留进度并继续可做工作

网络不可达、权限不足、下载校验失败、平台不支持或安装后仍不能执行时，保留 method=hugo、已有配置、栏目、素材、设计与代码。区分失败步骤，记录实际命令、错误、已尝试的修复与恢复入口；阻断范围是依赖该工具的预览/构建，不回退到初始化、不要求重新回答建站问卷、不静默换成纯静态。

有明确可修正原因时修正后重试；同一原因持续失败就停止重复安装或请求同一权限，不无限轮换安装器。暂时可以继续不依赖 Hugo 的内容、布局或源码工作，但不能把阻断状态记为实现完成、预览成功、构建成功或候选通过。确需用户操作时只说明这一项操作及原因；恢复后从原步骤继续。

本次环境探测、安装/复用方式、官方来源、确切版本与 edition、宿主/架构、实际可执行路径、校验与命令结果、尚未解决的错误写入现有 docs/site/runtime.md 的环境记录区。只保存与本工具有关的信息，不复制完整环境变量或秘密；失败时未运行的步骤写“未执行”，不填成功占位。未进入候选时不要创建候选证据来冒充验证；真正候选仍按验收规范记录。

## 实现与构建

下游实现阶段建立并观察真实 Hugo 工程，内容、layouts、assets/static 与站点配置各有职责；主题按品牌与维护需要选用，不默认下载任意主题或把主题示例内容当正式网站。确认实际 Hugo 版本和所用模板/资源处理功能，只有真实要求时才加入 Go、Sass 等额外依赖。

将 profile.languages 映射为 Hugo languages 配置时，不把带规范大小写的 BCP 47 标签直接当成内部 language key。为兼容不同 Hugo 版本，内部 key 和公开路径使用稳定小写形式（例如 profile 的 `zh-CN` 映射为 key `zh-cn`），`defaultContentLanguage` 指向该 key；同时在当前版本支持的 `locale`，或旧版本的 `languageCode` 字段中保留规范标签 `zh-CN`，供 HTML `lang`、元数据和本地化使用。`defaultContentLanguageInSubdir` 按 profile.urlStrategy 设置，并逐语言核对生成路径与 [语言规范](../I18N.md) 一致。页面翻译使用同一逻辑身份（适用时 translationKey），共享组件文案进入 i18n 资源。不得把 Hugo 的缺少翻译处理直接当成内容审核。

使用实际 Hugo 命令运行预览和构建，核对当前版本帮助及配置，记录输出目录与生产参数；部署静态构建产物，不把开发服务器当成正式托管。官方用法见 [Hugo 基础用法](https://gohugo.io/getting-started/usage/)，语言配置见 [Configure languages](https://gohugo.io/configuration/languages/)。

按 structure.md 的最终系统输出逐项映射 404、sitemap、robots、订阅源和其他输出，采用与不采用都要落实到当前项目配置。Hugo 默认会生成 sitemap 和多类 RSS feed；不采用时使用当前版本支持的 `disableKinds`、`outputs`、`enableRobotsTXT` 及模板/静态文件清理精确关闭相关产物，不能让框架或主题默认值覆盖 structure.md。采用时配置真实路径、语言范围和对应模板。本地构建使用报告中精确 previewOrigin 对应的预览 baseURL，所有预览页设置 noindex，仅对 adopt 的 sitemap/robots 生成本地版本，omit 保持缺席；正式域名可以未知。以后明确做上线准备时再使用已确认的生产 baseURL 重新生成系统输出，不能把本地 URL 当正式 URL。构建后逐项验证“采用则存在且正确、不采用则产物缺席”。生成 `404.html` 不证明托管端会返回 404，部署配置与正式随机错误路径仍需验证。当前能力依据见 [Sitemap templates](https://gohugo.io/templates/sitemap/)、[RSS templates](https://gohugo.io/templates/rss/) 与 [Hugo settings](https://gohugo.io/configuration/all/)，实施时按实际版本复核。

分析启用时从 `.harness/analytics.json` 派生一个共享加载 partial，并由所有适用公开页面统一引用。不得把 Tracking ID 复制到多个模板或把第三方脚本写回配置；环境、正式 origin、同意状态和事件白名单在共享层判断。

验证代表页面、列表/详情（实际存在时）、语言切换和正式构建草稿排除。Hugo 构建成功不能证明表单接收成功；表单仍走明确的外部或服务端接入。

每次交付构建/打包先按 [独立产物与干净构建](../BUILD_ARTIFACTS.md) 保留旧输出并准备空目录，再执行本站实际命令。撤稿、路径变化和系统输出省略必须核对旧文件缺席；不得仅复用 public/dist 并把退出 0 当作已清理。
