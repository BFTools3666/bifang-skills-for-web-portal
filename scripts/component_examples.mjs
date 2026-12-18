import fs from 'node:fs';
import path from 'node:path';
import { ROOT, check, cli, jsonBytes, options, plain, readJson, readText, stat } from './io.mjs';
import { navigation, collection, downloads, pricing, faq, escape as e } from './component_markup.mjs';

// 文章正文只从内置素材取用，示例套餐与平台文案不进入业务站点。
export function sampleData(language) {
  const t = (zh, en) => language === 'en' ? en : zh;
  const source = readJson(path.join(ROOT, 'assets/demo/content.' + language + '.json'));
  const items = source.collections.articles.items.map(item => ({ ...item, href: t('', 'en-') + item.slug + '.html',
    image: '../../assets/demo/shared-cover.svg', alt: item.coverAlt, date: item.publishedAt }));
  return {
    navigation: {
      id: "primary",
      title: t("组件参考", "Component library"),
      home: t("index.html", "en-index.html"),
      label: t("主导航", "Main navigation"),
      openMenu: t("打开菜单", "Open menu"),
      closeMenu: t("关闭菜单", "Close menu"),
      links: [
        { label: t("文章", "Articles"), href: t("index.html#articles", "en-index.html#articles") },
        { label: t("方案", "Plans"), href: t("index.html#pricing", "en-index.html#pricing") },
      ],
      cta: { label: t("下载", "Download"), href: t("index.html#downloads", "en-index.html#downloads") },
      languageCode: t("ZH", "EN"),
      languageLabel: t("选择语言，当前为简体中文", "Choose language, current language English"),
      languages: [
        { label: "简体中文", lang: "zh-CN", href: "index.html", current: t(true, false) },
        { label: "English", lang: "en", href: "en-index.html", current: t(false, true) },
      ],
    },
    collection: {
      id: "articles",
      title: t("博客", "Blog"),
      mode: "compact",
      pageSize: 12,
      columns: 3,
      items: items,
      summaryLabel: t("第 {from}–{to} 篇，共 {total} 篇", "{from}–{to} of {total} articles"),
      pageLabel: t("第 {page} 页", "Page {page}"),
      pageNavLabel: t("文章分页", "Article pages"),
      searchLabel: t("搜索文章", "Search articles"),
      categoryLabel: t("分类", "Category"),
      tagLabel: t("标签", "Tag"),
      allLabel: t("全部", "All"),
      searchButton: t("搜索", "Search"),
      resetButton: t("清除筛选", "Clear filters"),
      noContentLabel: t("还没有文章，欢迎稍后再来。", "No articles yet. Check back soon."),
      emptyLabel: t("没有找到匹配文章，试试其他关键词。", "No matching articles. Try another search."),
    },
    downloads: {
      label: t("选择下载平台", "Choose a platform"),
      platforms: [
        {
          title: "Windows",
          requirement: "Windows 10 / 11",
          version: "1.0.0",
          date: "2026-01-24",
          detailsLabel: t("系统要求与安装说明", "Requirements and installation"),
          fileInfo: t("标准安装版 · 安装空间约 120 MB", "Standard installer · About 120 MB of disk space"),
          installation: t("关闭旧版本后安装，完成后从应用列表打开。", "Close the previous version, install, then open from your applications."),
          actions: [ { label: t("下载 x64 版", "Download for x64"), href: t("windows.html", "en-windows.html") } ],
        },
        {
          title: "macOS",
          requirement: "macOS 13+",
          version: "1.0.0",
          date: "2026-01-24",
          detailsLabel: t("系统要求与安装说明", "Requirements and installation"),
          fileInfo: t("标准安装版 · 安装空间约 120 MB", "Standard installer · About 120 MB of disk space"),
          installation: t("关闭旧版本后安装，完成后从应用列表打开。", "Close the previous version, install, then open from your applications."),
          actions: [
            {
              label: t("下载 Apple silicon 版", "Download for Apple silicon"),
              href: t("mac-arm.html", "en-mac-arm.html"),
            },
            { label: t("下载 Intel 版", "Download for Intel"), href: t("mac-intel.html", "en-mac-intel.html") },
          ],
        },
      ],
      installation: {
        title: t("安装与开始使用", "Install and get started"),
        steps: [
          t("选择与你设备和处理器相符的版本。", "Choose the version for your device and processor."),
          t("打开安装程序，并按提示完成安装。", "Open the installer and follow its instructions."),
          t("启动应用，按首次使用指引创建工作空间。", "Open the application and follow the first-use guide."),
        ],
      },
      resources: [
        {
          label: t("首次使用帮助", "Getting started"),
          href: t("first-visit-checklist.html", "en-first-visit-checklist.html"),
        },
        { label: t("了解版本更新", "Read about updates"), href: t("read-updates.html", "en-read-updates.html") },
      ],
      historyTitle: t("历史版本与说明", "Release history"),
      history: [
        {
          version: "1.0.0",
          date: "2026-01-24",
          summary: t("整理首次使用引导与分类入口。", "Refined first-use guidance and category navigation."),
          links: [
            {
              label: t("查看版本说明", "Read release notes"),
              href: t("release-1-0-0.html", "en-release-1-0-0.html"),
            },
          ],
        },
        {
          version: "0.9.0",
          date: "2026-01-10",
          summary: t("增加内容整理和导出入口。", "Added content organization and export entry points."),
          links: [
            {
              label: t("查看版本说明", "Read release notes"),
              href: t("release-0-9-0.html", "en-release-0-9-0.html"),
            },
          ],
        },
        {
          version: "0.8.0",
          date: "2025-12-20",
          summary: t("提供基础工作空间与阅读功能。", "Introduced basic workspaces and reading features."),
          links: [
            {
              label: t("查看版本说明", "Read release notes"),
              href: t("release-0-8-0.html", "en-release-0-8-0.html"),
            },
          ],
        },
      ],
      licenseNote: t("使用前请阅读所选版本的许可说明，并保留自己的内容备份。", "Read the license supplied with your chosen version and keep a backup of your content."),
    },
    pricing: {
      label: t("选择适合的方案", "Choose your plan"),
      plans: [
        {
          name: t("入门", "Starter"),
          price: "¥0",
          period: t("/ 月", "/ month"),
          description: t("从个人使用开始", "Start with personal use"),
          features: [ t("个人工作空间", "Personal workspace"), t("基础内容整理", "Essential content tools") ],
          href: t("index.html#downloads", "en-index.html#downloads"),
          actionLabel: t("开始使用", "Get started"),
          prices: [
            { period: "month", amount: "¥0", unit: t("/ 月", "/ month"), note: t("长期免费", "Free to use") },
            { period: "year", amount: "¥0", unit: t("/ 月", "/ month"), note: t("长期免费", "Free to use") },
          ],
        },
        {
          name: "Plus",
          price: "¥49",
          period: t("/ 月", "/ month"),
          description: t("适合持续使用", "For regular use"),
          features: [ t("五个工作空间", "Five workspaces"), t("自定义分类", "Custom categories"), t("内容导出", "Content export") ],
          href: t("index.html#downloads", "en-index.html#downloads"),
          actionLabel: t("开始使用", "Get started"),
          prices: [
            { period: "month", amount: "¥49", unit: t("/ 月", "/ month"), note: t("每月支付", "Billed monthly") },
            {
              period: "year",
              amount: "¥39",
              unit: t("/ 月", "/ month"),
              note: t("按年支付 ¥468", "Billed yearly at ¥468"),
            },
          ],
        },
        {
          name: "Team",
          price: "¥149",
          period: t("/ 月", "/ month"),
          description: t("适合小团队协作", "For small teams"),
          features: [
            t("共享工作空间", "Shared workspaces"),
            t("成员权限管理", "Member permissions"),
            t("优先支持", "Priority support"),
          ],
          href: t("index.html#downloads", "en-index.html#downloads"),
          actionLabel: t("开始使用", "Get started"),
          prices: [
            { period: "month", amount: "¥149", unit: t("/ 月", "/ month"), note: t("每月支付", "Billed monthly") },
            {
              period: "year",
              amount: "¥119",
              unit: t("/ 月", "/ month"),
              note: t("按年支付 ¥1428", "Billed yearly at ¥1428"),
            },
          ],
        },
      ],
      id: "plans",
      periodsLabel: t("计费周期", "Billing period"),
      defaultPeriod: "month",
      periodStatus: t("当前选择：{label}", "Selected: {label}"),
      periods: [ { id: "month", label: t("月付", "Monthly") }, { id: "year", label: t("年付", "Yearly") } ],
      billingNote: t("价格以人民币计。按年支付的套餐显示折合月价和全年总额。", "Prices are in CNY. Annual plans show the monthly equivalent and yearly total."),
      comparison: {
        title: t("比较方案权益", "Compare features"),
        featureLabel: t("权益", "Feature"),
        rows: [
          { label: t("工作空间", "Workspaces"), values: [ "1", "5", t("团队共享", "Shared with team") ] },
          {
            label: t("内容导出", "Content export"),
            values: [ t("基础格式", "Basic formats"), t("多种格式", "Multiple formats"), t("多种格式", "Multiple formats") ],
          },
          {
            label: t("支持方式", "Support"),
            values: [ t("帮助中心", "Help center"), t("邮件支持", "Email support"), t("优先支持", "Priority support") ],
          },
        ],
      },
      faq: {
        title: t("方案常见问题", "Plan questions"),
        headingLevel: 3,
        items: [
          {
            question: t("可以先使用免费方案吗？", "Can I start with the free plan?"),
            answer: t("可以，入门方案提供一个个人工作空间，适合先熟悉基础功能。", "Yes. Starter provides one personal workspace for exploring the core features."),
          },
          {
            question: t("年付价格如何计算？", "How does annual billing work?"),
            answer: t("年付方案一次支付全年费用，套餐卡同时列出折合月价和全年总额。", "Annual plans are paid once per year. Each card shows the monthly equivalent and total annual charge."),
          },
          {
            question: t("如何选择合适的方案？", "Which plan should I choose?"),
            answer: t("个人初次使用可从入门开始；需要更多工作空间可选 Plus；多人共用时查看 Team 的权限与协作权益。", "Start with Starter for personal use, choose Plus for more workspaces, or compare Team for shared work and permissions."),
          },
        ],
      },
    },
  };
}

function document(language, title, nav, body, scripts = false) {
  const js = scripts ? ['pricing', 'collection-state', 'content-list'].map(name =>
    `<script defer src="../../assets/components/${name}.js"></script>`).join('') : '';
  const skip = language === 'en' ? 'Skip to content' : '跳到正文';
  return `<!doctype html><html lang="${language}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>${e(title)}</title>
<link rel="stylesheet" href="../../assets/website-base/responsive.css">
<link rel="stylesheet" href="../../assets/components/components.css">
<script defer src="../../assets/website-base/interactions.js"></script>${js}</head><body>
<a class="wh-skip" href="#main-content">${skip}</a>${navigation(nav)}
<main class="wh-container wh-section wh-stack" id="main-content" tabindex="-1">${body}</main></body></html>
`;
}

function paragraphs(markdown) {
  return markdown.split('\n\n').map(block => {
    if (block.startsWith('## ')) return '<h2>' + e(block.slice(3)) + '</h2>';
    if (block.startsWith('- ')) return '<ul>' + block.split('\n').map(line => '<li>' + e(line.slice(2)) + '</li>').join('') + '</ul>';
    return '<p>' + e(block) + '</p>';
  }).join('');
}

export function previewFiles() {
  const result = {};
  for (const language of ['zh-CN', 'en']) {
    const t = (zh, en) => language === 'en' ? en : zh;
    const prefix = t('', 'en-');
    const data = sampleData(language);
    const { navigation: nav, collection: listing, downloads: download, pricing: plans } = data;
    function page(slug, title, body, scripts = false) {
      check(/^[a-z0-9-]+$/.test(slug), 'invalid example slug');
      const languages = nav.languages.map(x => ({ ...x, href: (x.lang === 'en' ? 'en-' : '') + slug + '.html' }));
      result[`examples/components/${prefix}${slug}.html`] = document(language, title, { ...nav, languages }, body, scripts);
    }
    const note = t('工程组件参考：只迁移需要的组件并适配内容与品牌。此处套餐和平台资料为模拟样本。',
      'Engineering reference: copy the selected component and adapt its data and brand. Sample plans and platforms are fictional.');
    page('index', nav.title, `<h1>${nav.title}</h1><p class="wh-prose">${note}</p><div id="articles" class="wh-section">${collection(listing)}</div>` +
      `<div id="pricing" class="wh-section wh-stack"><h2>${t('方案与权益', 'Plans')}</h2>${pricing(plans)}</div>` +
      `<div id="downloads" class="wh-section wh-stack"><h2>${t('选择平台，开始使用', 'Download')}</h2>${downloads(download)}</div>`, true);
    result[`examples/components/data.${language}.json`] = jsonBytes(data).toString();
    for (const item of listing.items) {
      page(item.slug, item.title, `<article class="wh-prose"><a href="${prefix}index.html#articles">${t('返回文章列表', 'Back to articles')}</a>` +
        `<h1>${e(item.title)}</h1><p>${e(item.author)} · <time datetime="${e(item.date)}">${e(item.date)}</time></p>` +
        `<img src="${item.image}" width="960" height="540" alt="${e(item.alt)}">${paragraphs(item.body)}</article>`);
    }
    for (const [slug, platform] of [['windows', 'Windows x64'], ['mac-arm', 'macOS Apple silicon'], ['mac-intel', 'macOS Intel']]) {
      const title = platform + t(' 安装指南', ' installation');
      const steps = t(['打开安装程序', '按提示完成安装', '从应用列表打开'],
        ['Open the installer', 'Follow the installation steps', 'Open the application']);
      page(slug, title, `<article class="wh-prose"><h1>${title}</h1><p>${t('版本', 'Version')} 1.0.0 · ${platform}</p><ol>` +
        steps.map(step => '<li>' + step + '</li>').join('') + `</ol><p><a href="${prefix}index.html#downloads">${t('选择其他平台', 'Choose another platform')}</a></p></article>`);
    }
    for (const release of download.history) {
      const title = t('版本 ', 'Release ') + release.version;
      const tip = t('升级前保留内容备份，并核对当前平台的运行要求。', 'Keep a backup before updating and review the current platform requirements.');
      page('release-' + release.version.replaceAll('.', '-'), title,
        `<article class="wh-prose"><h1>${e(title)}</h1><time datetime="${release.date}">${release.date}</time><p>${e(release.summary)}</p><p>${tip}</p>` +
        `<a href="${prefix}index.html#downloads">${t('返回下载', 'Back to downloads')}</a></article>`);
    }
    const heading = t('列表边界', 'Collection states');
    const sections = [0, 1, 2, 3].map(count => {
      const subset = { ...listing, id: 'boundary-' + count, title: count + t(' 条内容', ' items'), items: structuredClone(listing.items.slice(0, count)) };
      if (count === 3) {
        subset.items[0].title = t('较长标题应当自然换行并保留完整阅读入口，不应撑宽页面或通过截断隐藏关键信息',
          'A long title that should wrap naturally without hiding the article or stretching the full page');
        subset.items[1].image = '';
        subset.columns = 4;
      }
      return collection(subset);
    });
    page('states', heading, '<h1>' + heading + '</h1>' + sections.join(''), true);
    if (language === 'zh-CN') {
      for (const [name, html] of Object.entries({ navigation: navigation(nav), 'content-list': collection(listing),
        downloads: downloads(download), pricing: pricing(plans), faq: faq(plans.faq) })) {
        result[`templates/components/plain/${name}.html`] = html + '\n';
      }
    }
  }
  return result;
}

if (import.meta.main) cli(() => {
  const { refresh = false } = options([], ['refresh']);
  check(readJson(path.join(ROOT, 'harness.json')).kind === 'harness', 'reference refresh is source-only');
  const planned = previewFiles();
  const changed = Object.keys(planned).filter(name => {
    const file = plain(path.join(ROOT, name));
    return !stat(file) || readText(file).replaceAll('\r\n', '\n') !== planned[name];
  });
  if (refresh) for (const name of changed) {
    const file = plain(path.join(ROOT, name));
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, planned[name]);
  }
  if (changed.length && !refresh) process.exitCode = 1;
  return { changed, refreshed: refresh };
});
