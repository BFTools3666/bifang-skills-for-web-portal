import { check } from './io.mjs';

// 组件只渲染显式传入的本地化数据，文本与链接分别转义。
export const escape = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#x27;');
const e = escape;

export function url(value) {
  check(typeof value === 'string' && value && value.trim() === value && !value.startsWith('//') && !/[\\\x00-\x1f]/.test(value),
    'invalid component URL');
  check(!/^[a-z][\w+.-]*:/i.test(value) || /^https?:/i.test(value), 'unsupported component URL');
  return e(value);
}

function link(label, href, cls = '', current = false) {
  return `<a class="${e(cls)}" href="${url(href)}"${current ? ' aria-current="page"' : ''}>${e(label)}</a>`;
}

const links = (items, cls = '') => items.map(a => link(a.label, a.href, cls)).join('');
const list = values => values.map(v => `<li>${e(v)}</li>`).join('');

export function navigation(data) {
  const panel = e(data.id) + '-panel';
  const items = data.links.map(x => `<li>${link(x.label, x.href, '', x.current)}</li>`).join('');
  let tools = data.cta ? link(data.cta.label, data.cta.href, 'wh-action wh-nav__cta') : '';
  if (data.languages?.length > 1) {
    const languages = data.languages.map(x => `<li><a href="${url(x.href)}" lang="${e(x.lang)}" hreflang="${e(x.lang)}"${x.current ? ' aria-current="true"' : ''}>${e(x.label)}</a></li>`).join('');
    tools += `<details class="wh-language" data-wh-language>
<summary aria-label="${e(data.languageLabel)}"><span aria-hidden="true">${e(data.languageCode)}</span>
<svg class="wh-language__chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor"/></svg></summary>
<ul class="wh-nav__languages">${languages}</ul></details>`;
  }
  return `<header class="wh-site-header">
<nav class="wh-nav wh-container" data-wh-nav aria-label="${e(data.label)}">
${link(data.title, data.home, 'wh-nav__brand')}
<button class="wh-nav__toggle wh-action wh-action--secondary" type="button" hidden data-wh-nav-toggle aria-expanded="false" aria-controls="${panel}">
<span class="wh-sr-only" data-wh-nav-label data-open-label="${e(data.openMenu)}" data-close-label="${e(data.closeMenu)}">${e(data.openMenu)}</span>
<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.5">
<path class="wh-nav__icon--open" d="M3 5h14M3 10h14M3 15h14"/><path class="wh-nav__icon--close" d="m4 4 12 12M16 4 4 16"/></svg></button>
<div id="${panel}" class="wh-nav__panel"><ul class="wh-nav__list">${items}</ul>
<div class="wh-nav__tools">${tools}</div></div></nav></header>`;
}

export function collection(data) {
  const { items, mode = 'compact', columns = 3, pageSize = 12 } = data;
  check(['compact', 'complete'].includes(mode), 'invalid collection mode');
  check([3, 4].includes(columns) && Number.isInteger(pageSize) && pageSize >= 1, 'invalid list layout');
  check(items.length === new Set(items.map(i => i.id)).size, 'duplicate collection ID');
  function options(values) {
    return `<option value="">${e(data.allLabel)}</option>` + [...new Set(values)].sort().map(v => `<option value="${e(v)}">${e(v)}</option>`).join('');
  }
  const filters = mode !== 'complete' ? '' :
    `<label class="wh-field">${e(data.categoryLabel)}<select name="category">${options(items.map(x => x.category))}</select></label>` +
    `<label class="wh-field">${e(data.tagLabel)}<select name="tag">${options(items.flatMap(x => x.tags))}</select></label>`;
  const cards = items.map(x => {
    const image = x.image ? `<a class="wh-collection-cover" href="${url(x.href)}" aria-label="${e(x.title)}"><img src="${url(x.image)}" width="960" height="540" loading="lazy" alt="${e(x.alt)}"></a>` : '';
    const tags = '[' + x.tags.map(t => JSON.stringify(t)).join(', ') + ']';
    return `<li data-collection-item data-item-id="${e(x.id)}" data-category="${e(x.category)}" data-tags="${e(tags)}">
<article class="wh-collection-card">${image}<p class="wh-collection-meta">${e(x.category)}</p>
<h3>${link(x.title, x.href)}</h3><p>${e(x.summary)}</p>
<p class="wh-collection-meta"><span>${e(x.author)}</span><time datetime="${e(x.date)}">${e(x.dateLabel ?? x.date)}</time></p>
<ul class="wh-collection-tags">${list(x.tags)}</ul></article></li>`;
  }).join('');
  return `<section class="wh-stack" data-wh-collection="${e(data.id)}" data-page-size="${pageSize}" data-summary="${e(data.summaryLabel)}" data-page-label="${e(data.pageLabel)}" data-no-results="${e(data.emptyLabel)}" data-no-content="${e(data.noContentLabel)}">
<h2 tabindex="-1" data-collection-heading>${e(data.title)}</h2>
<form class="wh-collection-form" data-collection-form hidden role="search" aria-label="${e(data.searchLabel)}">
<label class="wh-field">${e(data.searchLabel)}<input name="q" type="search"></label>
${filters}
<button class="wh-action" type="submit">${e(data.searchButton)}</button>
<button class="wh-action wh-action--secondary" type="button" data-collection-reset>${e(data.resetButton)}</button></form>
<p role="status" data-collection-status hidden></p>
<div class="wh-stack" data-collection-empty${items.length ? ' hidden' : ''}><p data-collection-empty-text>${e(items.length ? data.emptyLabel : data.noContentLabel)}</p>
<button class="wh-action wh-action--secondary" type="button" data-collection-reset${items.length ? '' : ' hidden'}>${e(data.resetButton)}</button></div>
<ul class="wh-collection-grid" data-columns="${columns}">${cards}</ul>
<nav class="wh-pagination" aria-label="${e(data.pageNavLabel)}" data-collection-pages hidden></nav></section>`;
}

export function faq(data) {
  const level = data.headingLevel ?? 2;
  check([2, 3].includes(level), 'FAQ headingLevel must be 2 or 3');
  const rows = data.items.map(x => `<details><summary>${e(x.question)}</summary><div class="wh-stack"><p>${e(x.answer)}</p><div class="wh-actions">${links(x.links ?? [])}</div></div></details>`).join('');
  return `<section class="wh-faq wh-stack"><h${level}>${e(data.title)}</h${level}>${rows}</section>`;
}

export function downloads(data) {
  const cards = data.platforms.map(x => `<article class="wh-download-card">
<h3>${e(x.title)}</h3><p>${e(x.requirement)}</p>
<p class="wh-muted">${e(x.version)} · ${e(x.date)}</p>
<div class="wh-actions">${links(x.actions, 'wh-action')}</div><details><summary>${e(x.detailsLabel)}</summary>
<p>${e(x.fileInfo)}</p><p>${e(x.installation)}</p></details></article>`).join('');
  let extra = '';
  if (data.installation) extra += `<section class="wh-prose"><h3>${e(data.installation.title)}</h3><ol>${list(data.installation.steps)}</ol></section>`;
  if (data.resources?.length) extra += `<div class="wh-actions">${links(data.resources)}</div>`;
  if (data.history?.length) {
    extra += `<section class="wh-stack"><h3>${e(data.historyTitle)}</h3>`;
    for (const x of data.history) {
      extra += `<details class="wh-release"><summary>${e(x.version)} · <time datetime="${e(x.date)}">${e(x.date)}</time></summary><div class="wh-stack"><p>${e(x.summary)}</p><div class="wh-actions">${links(x.links)}</div></div></details>`;
    }
    extra += '</section>';
  }
  if (data.licenseNote) extra += `<p class="wh-prose">${e(data.licenseNote)}</p>`;
  return `<section class="wh-stack" aria-label="${e(data.label)}"><div class="wh-downloads">${cards}</div>${extra}</section>`;
}

export function pricing(data) {
  const { plans, periods = [], comparison } = data;
  const keys = periods.map(p => p.id);
  let controls = '', extra = '';
  if (periods.length) {
    check(keys.length >= 2 && new Set(keys).size === keys.length && keys.includes(data.defaultPeriod), 'invalid pricing periods/defaultPeriod');
    check(plans.every(plan => plan.prices.length === keys.length && keys.every(k => plan.prices.some(p => p.period === k))),
      'each plan must cover every pricing period exactly once');
    const radios = periods.map(p => `<label><input type="radio" name="${e(data.id)}-period" value="${e(p.id)}" data-label="${e(p.label)}"${p.id === data.defaultPeriod ? ' checked' : ''}> ${e(p.label)}</label>`).join('');
    controls = `<fieldset class="wh-billing" data-pricing-periods hidden><legend>${e(data.periodsLabel)}</legend>${radios}</fieldset><p role="status" data-pricing-status hidden></p>`;
  }
  const cards = plans.map(x => {
    const amounts = periods.length ? x.prices.map(p => `<div data-plan-price="${e(p.period)}"><p><span class="wh-plan__price">${e(p.amount)}</span> ${e(p.unit)}</p><p class="wh-muted">${e(p.note)}</p></div>`).join('')
      : `<p><span class="wh-plan__price">${e(x.price)}</span> ${e(x.period)}</p>`;
    return `<article class="wh-plan" data-pricing-plan><h3>${e(x.name)}</h3><p>${e(x.description)}</p>${amounts}<ul>${list(x.features)}</ul>${link(x.actionLabel, x.href, 'wh-action')}</article>`;
  }).join('');
  if (comparison) {
    const head = plans.map(x => `<th scope="col">${e(x.name)}</th>`).join('');
    const rows = comparison.rows.map(x => {
      check(x.values.length === plans.length, 'comparison cells must match plan count');
      return `<tr><th scope="row">${e(x.label)}</th>${x.values.map(v => `<td>${e(v)}</td>`).join('')}</tr>`;
    }).join('');
    extra += `<div class="wh-comparison" tabindex="0" role="region" aria-label="${e(comparison.title)}"><table><caption>${e(comparison.title)}</caption><thead><tr><th scope="col">${e(comparison.featureLabel)}</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  if (data.faq) extra += faq(data.faq);
  const note = data.billingNote ? `<p class="wh-prose">${e(data.billingNote)}</p>` : '';
  return `<section class="wh-stack" data-wh-pricing aria-label="${e(data.label)}" data-period-status="${e(data.periodStatus ?? '{label}')}">${note}${controls}<div class="wh-pricing">${cards}</div>${extra}</section>`;
}
