# 响应式实施配方

这是一组可局部复制的布局和交互积木，不是安装好的主题或网站生成器。依据已选页面/档位和品牌采用；不用的类/脚本不必复制。基础文件没有业务正文、远程字体、第三方依赖、追踪或网络请求：

- [responsive.css](../assets/website-base/responsive.css)：中性 tokens、流式容器、图文/网格、内容/媒体、导航、表单和原生 FAQ 样式。
- [interactions.js](../assets/website-base/interactions.js)：渐进增强的非模态移动导航；FAQ 用原生 details，不需要脚本。

## 采用顺序

1. 先完成真实内容、栏目/档位与视觉方式，不用基线跳过用户选择。
2. 选出本站需要的模块，复制到独立网站实际资源目录。基线的重置和 tokens 影响全页；已有设计系统时优先只移植所需类和导航脚本，避免叠加两套 reset。
3. 在基线之后加入本站 tokens/样式，匹配真实品牌。默认黑白蓝灰仅保证积木能读，不是建议所有站点使用该配色。
4. 改内容结构和语义标记，按最长导航/译文调内容断点；验证具体页面和所有启用模块。只复制 CSS 不会自动获得页面、分页、表单接收等能力。

### 纯静态

将所用文件复制到网站公开资源下，如 assets/website-base/，在 HTML 中引入 CSS 和带 defer 的 JS。子目录页面与部署基路径使用本站正确相对 URL；不可在所有页面盲目复制相同的相对路径。没有折叠菜单时可以不引入 JS。把这些真实文件纳入 dist 的实际打包流程，不公开 Harness 文档或测试夹具。

### Hugo

无需 npm、Go Module 或 Hugo 资源编译管线即可使用：复制到本站 static/assets/website-base/，在共享 head/footer partial 中统一引用；使用实际项目的 URL helper 适配部署基路径，例如：

```html
<link rel="stylesheet" href="{{ "assets/website-base/responsive.css" | relURL }}">
<script defer src="{{ "assets/website-base/interactions.js" | relURL }}"></script>
```

网站主导航/页脚由共享 partial 与真实栏目数据生成；当前页标记、语言切换和路径按现有配置实现。上述片段只说明资源接入，不替代实际 Hugo 模板、语言内容和生成验证。

## 控件对齐与箭头空间

品牌覆盖时保留 DESIGN_STANDARDS 的导航对齐与下拉空间要求。中性 CSS 给导航链接/summary 统一行高、gap 与触控高度；自定义分组下拉也使用与语言相同的 SVG chevron，不换成字形箭头。保留现有开关状态管理；局部 CSS 不另造第二套菜单脚本。

wh-field 中的原生 select 使用单一 SVG 背景箭头和预留末端空间；RTL 调换箭头位置，高对比模式恢复原生箭头。不要删除 select 标签改成不可键盘操作的 div；复制样式后仍需用实际最长选项检查。

## 导航的语义契约

以下为结构说明，双花括号表示必须由真实数据或正式文案替换；不是可交付的示例正文。初始面板不能带 hidden，按钮初始带 hidden；JS 成功接管后才按 CSS 当前布局显示按钮/折叠面板。不要手写 data-enhanced，它是运行时状态。

```html
<a class="wh-skip" href="#main-content">跳到正文</a>
<header class="wh-site-header">
  <nav class="wh-nav wh-container" data-wh-nav aria-label="主导航">
    <a class="wh-nav__brand" href="{{home_url}}">{{site_title}}</a>
    <button class="wh-nav__toggle wh-action wh-action--secondary"
            type="button" hidden data-wh-nav-toggle
            aria-expanded="false" aria-controls="primary-navigation">
      <span class="wh-sr-only" data-wh-nav-label data-open-label="打开菜单" data-close-label="关闭菜单">打开菜单</span>
      <svg viewBox="0 0 20 20" aria-hidden="true" focusable="false" fill="none"
           stroke="currentColor" stroke-width="1.5">
        <path class="wh-nav__icon--open" d="M3 5h14M3 10h14M3 15h14"/>
        <path class="wh-nav__icon--close" d="m4 4 12 12M16 4 4 16"/>
      </svg>
    </button>
    <div id="primary-navigation" class="wh-nav__panel">
      <ul class="wh-nav__list">
        <li><a href="{{home_url}}" aria-current="page">首页</a></li>
        <li><a href="{{selected_page_url}}">{{selected_page_title}}</a></li>
      </ul>
      <div class="wh-nav__tools">
        <a class="wh-action wh-nav__cta" href="{{real_primary_url}}">{{primary_action}}</a>
        <details class="wh-nav__language-group wh-language" data-wh-language>
          <summary id="primary-language-label" aria-label="选择语言，当前为简体中文">
            <span aria-hidden="true">ZH</span>
            <svg class="wh-language__chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>
          </summary>
          <ul class="wh-nav__languages" aria-labelledby="primary-language-label">
            <li><a href="{{current_page_zh_url}}" lang="zh-CN" hreflang="zh-CN"
                   aria-current="true">简体中文</a></li>
            <li><a href="{{current_page_en_url}}" lang="en" hreflang="en">English</a></li>
          </ul>
        </details>
      </div>
    </div>
  </nav>
</header>
<main id="main-content" tabindex="-1">
  <!-- 已选择并填入真实资料的页面区块 -->
</main>
```

- 每个面板 ID 在同一页唯一，aria-controls 指向本 nav 内的面板。普通网站导航不加 role=menu。
- 示例展示完整的主链接、语言辅助区和主 CTA。按已选栏目生成真实链接，数量不受示例的两项限制；同一目的地已作为主 CTA 时不必再重复成普通菜单项。单语言移除整个语言区，没有主要行动时移除 CTA，避免空容器占位；不要复制示例语言或错误地给每页“首页”都加当前标记。
- 语言用原生 details/summary 展开所有启用语言；即使两语言也不直接跳转。无 JS 仍可操作，增强脚本补 Escape/外部点击/焦点离开关闭，Escape 先关语言再关移动导航；summary 仅显示当前缩写（ZH/EN 等），aria-label 使用完整语言名；展开列表显示全部语言自称与当前项，按钮位于 CTA 之后。全部本地化。
- 主栏目在移动端逐项整行纵排，触控面积包含整行；主 CTA 单独成行、使用可用宽度，语言入口位于其后，通过分组/分隔与主栏目区分。不能把桌面链接简单横排换行，再将语言和 CTA 分散到两角，便称为移动端设计。长菜单按真实栏目层级分组；贴顶容器在短屏内可滚动，不能裁断末尾链接或语言列表。
- 菜单按钮只显示图标：收起用三横线汉堡，展开用关闭叉号，CSS 随 aria-expanded 切换两条图形；不得在按钮旁显示开关文字或展开后仍显示汉堡。点击区至少 44 × 44 CSS px。专用 data-wh-nav-label 节点使用 wh-sr-only 仅视觉隐藏，保留读屏名称；同时提供 data-open-label 和 data-close-label 的本地化译文（如 Open menu / Close menu），不要用 hidden、display:none 或 aria-hidden 隐藏这段名称，也不要覆盖整颗按钮的 textContent 丢弃图标。语言标签和 nav 名称同样本地化。只给当前主栏目添加 aria-current=page，语言列表用 aria-current=true 标记当前语言。
- CSS 在 64rem 设置完整导航的示例展开点。以品牌、真实主栏目、语言区和 CTA 的总宽度及最长语言调整这一处媒体查询，拥挤时应延后展开，不通过缩小触控区硬塞；JS 从 --wh-nav-collapsed 读取同一状态，不需要再复制一个数字。
- 窄屏用非模态面板展开：点击打开后焦点留在按钮，Tab 进入链接，Escape 关闭并恢复按钮；Tab 离开导航或点击外部关闭。选择同页锚点时将焦点交给目标，浏览器负责原生锚点滚动。
- 跨断点打开/关闭面板时，焦点不会滞留隐藏链接或隐藏按钮。没有 body 滚动锁，所以开关无需重设页面位置，也不干扰内容滚动。
- 此脚本没有焦点圈定和背景 inert，不可仅加全屏遮罩就称作模态抽屉。真要采用模态抽屉，应单独实现设计标准要求的语义、背景、焦点和滚动恢复，并在本地实测。
- JavaScript 被禁用/载入失败时，导航面板原样可见、按钮不可见，窄屏退回普通文档流防止长菜单挡住整屏；CSS 被禁用时也是普通语义导航。不依赖远程脚本“恢复”内容。

## 贴顶导航

wh-site-header 放在 body 的直接子级，默认 sticky/top:0，桌面和手机滚动时保持可见；不要嵌在高度仅包住导航的小容器里或放在会截断 sticky 的滚动祖先内。若改用 fixed，必须补实际高度占位。--wh-anchor-offset 默认6rem，按实际导航高度及断点调整，跳到正文、同页锚点和键盘焦点都要实测无遮挡。桌面语言下拉保持 overflow 可见，窄屏面板允许在视口内滚动；移动导航断点改变时同步调整顶栏对应断点。

## 软件客户端下载的结构配方

软件默认先展示紧凑产品标题、一句用途和稳定版本，紧接下方平台下载卡；平台按钮不埋在全平台筛选表中。下例的 URL/版本/系统要求按真实数据或登记的 Demo 数据填入；Demo 的 download_url 指向完整下一界面，不能指向假安装包。Mac 架构在同一卡中呈现；只有实际支持的平台才用于正式内容。图标可用准确平台标识或纯文字，不以 Command 键符号冒充 macOS 标志。

```html
<section class="wh-downloads" aria-label="选择下载平台">
  <article class="wh-download-card">
    <h2>Windows</h2>
    <p>{{windows_requirement}} · {{windows_architecture}}</p>
    <p class="wh-muted">{{stable_version}} · {{release_date}}</p>
    <a class="wh-action" href="{{windows_download_url}}">下载 Windows 版</a>
    <details>
      <summary>系统要求与文件信息</summary>
      <dl><dt>文件</dt><dd>{{windows_filename}}</dd><dt>大小</dt><dd>{{windows_size}}</dd></dl>
      <p>{{windows_installation_note}}</p>
    </details>
  </article>
  <article class="wh-download-card">
    <h2>macOS</h2>
    <p>{{macos_requirement}}</p>
    <p class="wh-muted">{{stable_version}} · {{release_date}}</p>
    <div class="wh-actions">
      <a class="wh-action" href="{{mac_arm_download_url}}">下载 Apple silicon 版</a>
      <a class="wh-action wh-action--secondary" href="{{mac_intel_download_url}}">下载 Intel 版</a>
    </div>
    <details>
      <summary>系统要求与文件信息</summary>
      <p>{{mac_architecture_help}}</p>
      <dl><dt>Apple silicon</dt><dd>{{mac_arm_file_info}}</dd><dt>Intel</dt><dd>{{mac_intel_file_info}}</dd></dl>
    </details>
  </article>
</section>
```

下载卡之后依次安排简短安装/首次使用、帮助与更新日志、许可及技术详情；完善版的历史版本/筛选放在更下方。资料下载改用名称、用途、格式/大小与下载动作，不照搬软件平台卡。

## 流式布局配方

容器限制大屏阅读跨度并留流式边距；图文在窄屏为单列，60rem 示例断点以上为两列。DOM 先正文后媒体，阅读和键盘顺序不反转：

```html
<section class="wh-container wh-section wh-split" aria-labelledby="section-title">
  <div class="wh-stack">
    <h1 id="section-title">{{real_value_heading}}</h1>
    <p class="wh-prose">{{supported_description}}</p>
    <div class="wh-actions">
      <a class="wh-action" href="{{real_primary_url}}">{{primary_action}}</a>
      <a class="wh-action wh-action--secondary" href="{{real_secondary_url}}">{{secondary_action}}</a>
    </div>
  </div>
  <figure class="wh-media">
    <img src="{{local_image}}" width="{{actual_width}}" height="{{actual_height}}"
         alt="{{meaningful_description}}">
    <figcaption>{{source_or_explanation_if_needed}}</figcaption>
  </figure>
</section>
```

- wh-grid 使用 auto-fit/minmax，让同类条目在内容宽度允许时增加列；--wh-column-min 可逐区域覆盖。卡片边框/阴影不属于网格必需元素，文章行、功能说明或合作伙伴列表可各自设计。
- wh-prose 控制阅读宽度；长正文用标题/段落/list/quote，不把每段包成卡片。每种已选详情页保留正文、元信息、相关导航所需位置。
- wh-media 默认完整展示图像；允许裁切的照片才额外使用 wh-media--crop 与 --wh-media-ratio。实图缺失时按内容规范采用与主题有关的插图、文字构图或登记过的设计占位，保持成品版式；不得用“待补图片”文字或破损 img 撑高度，不以概念图替代事实证明。
- 真正宽表格或代码放在 wh-scroll-region；按实际需要加 tabindex=0、role=region 与清楚的 aria-label，使键盘用户进入局部滚动区。普通段落和页面根不能依靠横向滚动。
- wh-field 只负责布局；HTML 仍须提供 label/for、提示 ID、aria-describedby、必要类型和真实校验。错误应有文字，不只变红。
- FAQ 用 wh-faq 包裹原生 details/summary，不写 role=button、不重写键盘开关。若要求一次仅展开一项，再实现经实际验证的行为，不预建复杂组件库。

## 品牌覆盖与动效

在后加载的本站 CSS 覆盖 wh tokens；内容/字号/间距按视觉方向调整，并重新验证对比、焦点和所有状态。字体优先真实授权本地资源或 system stack，不能为“高级感”默认请求第三方字体。布局与核心内容不需要 JS 测尺寸。

基线不自带入场动画、视差、轮播和滚动劫持。确有表达需要时为少量组件加 transform/opacity 状态变化，并在 prefers-reduced-motion 下关闭；不要把状态通知、菜单功能或关键信息绑定到动画播放完成。

## 本地检查与夹具隔离

实际操作导航、CTA、所选组件，再截图。移动端分别查看默认闭合和用户展开后的完整菜单，检查按钮没有可见文字、汉堡/关闭图标与面板状态同步、读屏名称更新，以及主链接纵排、当前页、语言分组和主 CTA；若站点覆盖了基线 CSS，必须以覆盖后的页面重新操作。aria 属性正确或复用了本脚本，不能证明菜单版式可用。按设计标准检查 320/360/390/768/1024/1440 CSS px、连续调整宽度、短屏/横屏、200% 缩放、键盘、减少动画、无 JS 和缺图；用最长真实语言内容测试断点。样式源码里有媒体查询不等于已经适配。

正常 Demo 按 DEMO_CONTENT 复用够用的短样本和共享图，结合 PAGE_BLUEPRINTS 展示分类/标签/作者/日期、真实分页、下载平台与价格方案；不为演示布局额外扩写文章或逐项配图。少条目、空态、异常及失败状态使用隔离测试目录，测试入口不加入公开导航。完整 Demo 模拟内容按 DEMO_CONTENT 登记，与临时测试夹具区分；正式内容验收前替换或按 DEMO_CONTENT 记录用户点名保留例外，不能以没有真实素材为由做稀疏首稿。

基线的脚本/样式检查只能证明它们的对应范围；本站仍须记录真实浏览器结果及未测项，不能把复用资源的历史检查当成下游本次验收。

## 按内容选择完整区块

[布局参考](LAYOUT_PATTERNS.md) 把首屏、功能、费用、文章、下载和页脚落实成可运行范例；先填写 design 的区块构成表，再按需选择。它补充本页的基础组件，不取代本站内容、品牌、栏目决定或真实预览。范例留在工程目录，不整套复制到网站产物。

## 可复制组件

导航、列表、下载与价格的纯静态片段和 Hugo partial 见 [组件索引](COMPONENT_LIBRARY.md)；[接线指南](COMPONENT_ADAPTERS.md) 说明输入、路径与脚本。导航复用本页既有唯一行为逻辑，不因新增专项技能另造菜单。
