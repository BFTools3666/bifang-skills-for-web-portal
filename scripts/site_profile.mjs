import { check, object } from './io.mjs';

export const SITE_TEMPLATES = {
  marketing: ['营销型网站', 'marketing-standard', 'multi-page'],
  corporate: ['企业官网', 'corporate-standard', 'multi-page'],
  product: ['产品网站', 'product-standard', 'multi-page'],
  blog: ['博客站', 'blog-standard', 'multi-page'],
  landing: ['营销单页', 'landing-standard', 'single-page'],
};

export function normalizeLanguage(value) {
  check(typeof value === 'string' && /^[a-z]{2,3}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|\d{3}))?$/i.test(value),
    'language must use a supported tag such as en, zh-CN or zh-Hant-TW');
  const [language, ...parts] = value.toLowerCase().split('-');
  return [language, ...parts.map(p => p.length === 4 ? p[0].toUpperCase() + p.slice(1) : p.toUpperCase())].join('-');
}

// 草稿保留尚未确认的选择。已配置站点才补全对应站点类型的模板和页面结构。
export function normalizeProfile(value) {
  check(object(value), 'site profile must be a JSON object');
  const fields = ['schemaVersion', 'status', 'siteType', 'templateId', 'pageStructure', 'method',
    'defaultLanguage', 'multilingual', 'languages', 'urlStrategy', 'translationWorkflow'];
  const unknown = Object.keys(value).filter(key => !fields.includes(key)).sort();
  check(!unknown.length, 'unknown site profile fields: ' + unknown.join(', '));
  const { schemaVersion, status, siteType = 'marketing', method = null, multilingual = null } = value;
  check(schemaVersion === 3, 'site profile schemaVersion 3 required; migrate old choices explicitly');
  const configured = status === 'configured';
  check(configured || status === 'draft', 'status must be draft or configured');
  check(typeof siteType === 'string' && Object.hasOwn(SITE_TEMPLATES, siteType),
    'siteType must be marketing, corporate, product, blog or landing');
  const [, template, structure] = SITE_TEMPLATES[siteType];
  const templateId = value.templateId ?? (configured ? template : null);
  const pageStructure = value.pageStructure ?? (configured ? structure : null);
  check(configured ? templateId === template : templateId === null, configured
    ? 'templateId does not belong to siteType' : 'choose the content template in the downstream configured stage');
  check([null, 'single-page', 'multi-page'].includes(pageStructure), 'pageStructure must be single-page or multi-page when chosen');
  check(siteType !== 'landing' || pageStructure !== 'multi-page',
    'landing is a single marketing page; choose another type for multiple marketing pages');
  check(['hugo', 'plain-static'].includes(method) || (!configured && method === null),
    'method must be hugo or plain-static; draft may leave it null');
  const defaultLanguage = value.defaultLanguage == null ? null : normalizeLanguage(value.defaultLanguage);
  check(!configured || defaultLanguage, 'configured profile requires defaultLanguage');
  check(typeof multilingual === 'boolean' || (!configured && multilingual === null),
    'multilingual must be a boolean; draft may leave it null');
  check(value.languages == null || Array.isArray(value.languages), 'languages must be a list');
  const languages = (value.languages ?? []).map(normalizeLanguage);
  if (!languages.length && defaultLanguage && multilingual === false) languages.push(defaultLanguage);
  check(languages.length === new Set(languages).size, 'languages must not contain duplicates');
  check(!defaultLanguage || !languages.length || languages.includes(defaultLanguage), 'defaultLanguage must be included in languages');
  check(!(multilingual === false && languages.length > 1) && !(configured && multilingual && languages.length < 2),
    'multilingual does not match language count');
  const single = multilingual === false;
  const urlStrategy = value.urlStrategy ?? (single ? 'single' : null);
  const translationWorkflow = value.translationWorkflow ?? (single ? 'not-applicable' : null);
  const strategies = single ? ['single'] : multilingual ? ['prefix-all', 'prefix-secondary'] : [];
  const workflows = single ? ['not-applicable'] : multilingual ? ['manual', 'ai-assisted-reviewed'] : [];
  check(strategies.includes(urlStrategy) || (!configured && urlStrategy === null), 'urlStrategy must match the selected language mode');
  check(workflows.includes(translationWorkflow) || (!configured && translationWorkflow === null),
    'translationWorkflow must match the selected language mode');
  return { schemaVersion, status, siteType, templateId, pageStructure, method, defaultLanguage, multilingual,
    languages, urlStrategy, translationWorkflow };
}

export const initialProfile = () => normalizeProfile({ schemaVersion: 3, status: 'draft' });
