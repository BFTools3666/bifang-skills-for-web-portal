# 参考来源

通用资料核对日期：2026-09-17；Hugo 安装、发布入口及版本/环境命令补充核对：2026-10-10。实施具体网站时，对框架版本、服务 API、价格、隐私要求和可能变化的标准再查当时官方资料。

| 来源 | 用途 |
| --- | --- |
| [Hugo 安装：Windows](https://gohugo.io/installation/windows/) | 预编译包、edition 与现有 Windows 包管理器路线 |
| [Hugo 安装：macOS](https://gohugo.io/installation/macos/) | 预编译包、宿主架构与 Homebrew 路线 |
| [Hugo 安装：Linux](https://gohugo.io/installation/linux/) | 预编译包、仓库版本与受限安装方式 |
| [Hugo 官方发布](https://github.com/gohugoio/hugo/releases) | 安装时解析确切稳定版本及对应宿主资产 |
| [Hugo version](https://gohugo.io/commands/hugo_version/) 与 [Hugo env](https://gohugo.io/commands/hugo_env/) | 真实可执行文件与环境复验；不代替站点构建 |
| [Hugo 基础用法](https://gohugo.io/getting-started/usage/) | 内容构建、预览及实际版本核对 |
| [Hugo 语言配置](https://gohugo.io/configuration/languages/) | 默认语言和语言子目录配置 |
| [Hugo Sitemap templates](https://gohugo.io/templates/sitemap/) | sitemap 默认生成、模板与关闭方式 |
| [Hugo RSS templates](https://gohugo.io/templates/rss/) | RSS 默认输出、范围配置与关闭方式 |
| [Hugo 全部设置](https://gohugo.io/configuration/all/) | `disableKinds`、`enableRobotsTXT` 与输出相关配置 |
| [MDN BCP 47](https://developer.mozilla.org/en-US/docs/Glossary/BCP_47_language_tag) | 网站语言标签与语言、文字、地区的区分 |
| [Google 本地化页面](https://developers.google.com/search/docs/specialty/international/localized-versions) | hreflang 支持范围、互引和默认入口 |
| [Google 搜索开发指南](https://developers.google.com/search/docs/fundamentals/get-started-developers) | HTML 内容、链接、渲染与搜索基础 |
| [Google noindex](https://developers.google.com/search/docs/crawling-indexing/block-indexing) | 索引控制与 robots 的区别 |
| [Google Analytics 网站接入](https://developers.google.com/analytics/devguides/collection/ga4/web) | GA4 Web 数据流、Google tag 与 Measurement ID 接入边界 |
| [Google Analytics Measurement ID](https://support.google.com/analytics/answer/12270356) | `G-` 格式的 Web 数据流标识 |
| [百度统计代码获取](https://tongji.baidu.com/web/help/article?id=175) | 站点跟踪代码和站点 ID 来源 |
| [百度统计代码安装](https://tongji.baidu.com/web/help/article?id=94&type=0) | 异步统计代码的官方安装说明 |
| [Web Vitals](https://web.dev/articles/vitals) | LCP、INP、CLS 目标以及实验室/现场测量边界 |
| [WCAG 2.2](https://www.w3.org/TR/WCAG22/) | 可访问性要求与符合性边界 |

本模板的页面流程、技术偏好和 44 CSS px 触控建议是工程取舍，不是搜索引擎或标准组织对所有网站的强制要求。

## 本地 Harness 方法参考

2026-10-21 对照毕方桌面 Harness 版本202610201054，借鉴 mantine-list-view 的专项技能、组件资产、状态契约与检查清单组织方法，以及设计标准的精确路由。网站组件使用原生 HTML/CSS/JS、Node.js 纯函数与 Hugo partial 重新实现；未复制或安装 React/Mantine/design-taste-frontend 第三方源码，不继承其桌面技术栈、Git、像素审批或默认动效。工程自身许可与 NOTICE 保持不变。
