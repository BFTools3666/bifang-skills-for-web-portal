import { isIP, BlockList } from 'node:net';
import { check, object } from './io.mjs';

const catalog = {
  page_view: ['page_path', 'language', 'content_type', 'content_id'],
  cta_click: ['cta_id', 'placement', 'destination_type', 'page_id'],
  form_start: ['form_id', 'placement', 'page_id'],
  lead_accepted: ['form_id', 'page_id'],
  download_start: ['download_id', 'file_type', 'page_id'],
};
const sensitive = ['name', 'full_name', 'email', 'phone', 'telephone', 'mobile', 'address',
  'message', 'free_text', 'query_string', 'full_url'];

// 只按字面值检查生产源，不解析 DNS 或连接网络。排除本地、保留、文档和组播地址。
const reserved = new BlockList();
for (const prefix of ['0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16',
  '172.16.0.0/12', '192.0.0.0/24', '192.0.2.0/24', '192.88.99.0/24', '192.168.0.0/16', '198.18.0.0/15',
  '198.51.100.0/24', '203.0.113.0/24', '224.0.0.0/3', '::/96', '64:ff9b:1::/48', '100::/64',
  '2001::/23', '2001:db8::/32', '2002::/16', '3fff::/20', 'fc00::/7', 'fe80::/10', 'fec0::/10', 'ff00::/8']) {
  const [ip, bits] = prefix.split('/');
  reserved.addSubnet(ip, Number(bits), isIP(ip) === 4 ? 'ipv4' : 'ipv6');
}

export function origin(value) {
  const parts = typeof value === 'string' && /^https:\/\/(\[[\da-f:.]+\]|[a-z0-9.-]+)(?::(\d+))?\/?$/i.exec(value);
  check(parts, 'each production origin must be an exact HTTPS origin without path, query or credentials');
  const host = parts[1].toLowerCase().replace(/^\[|\]$/g, '');
  check(!parts[2] || (+parts[2] > 0 && +parts[2] <= 65535), 'production origin has an invalid port');
  const url = new URL(value);
  if (isIP(host)) {
    check(!reserved.check(host, isIP(host) === 4 ? 'ipv4' : 'ipv6'), 'production origin IP address must be globally routable');
  } else {
    check(url.hostname === host && host.length <= 253 && host.split('.').every(label =>
      /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)), 'production origin host must be an exact ASCII DNS name or IP address');
    check(host.includes('.'), 'production origin host must be a multi-label public DNS name');
    check(!/\.(local|localhost|test|invalid|example)$/.test(host), 'production origin host must not use localhost or a special-use DNS suffix');
    check(!/(^|\.)example\.(com|net|org)$/.test(host), 'production origin host must not use a reserved example domain');
  }
  return url.origin;
}

function identifier(value, field) {
  check(typeof value === 'string' && /^[a-z][a-z0-9_-]{0,63}$/.test(value),
    field + ' must use lowercase ASCII letters, numbers, underscore or hyphen');
  return value;
}

function provider(item) {
  check(object(item) && typeof item.type === 'string', 'each provider must be an object with a type');
  const { type, measurementId, siteId, adapterId } = item;
  const only = key => Object.keys(item).length === 2 && Object.hasOwn(item, key);
  if (type === 'google-analytics') {
    check(only('measurementId'), 'google-analytics requires only type and measurementId');
    check(typeof measurementId === 'string' && /^G-[A-Z0-9]{1,33}$/.test(measurementId), 'Google Analytics measurementId must use the G- format');
    return { type, measurementId };
  }
  if (type === 'baidu-analytics') {
    check(only('siteId'), 'baidu-analytics requires only type and siteId');
    check(typeof siteId === 'string' && /^[a-f0-9]{32}$/i.test(siteId), 'Baidu Analytics siteId must be a 32-character hexadecimal tracking ID');
    return { type, siteId: siteId.toLowerCase() };
  }
  check(type === 'custom', 'provider type must be google-analytics, baidu-analytics or custom');
  check(only('adapterId'), 'custom provider requires only type and adapterId; raw scripts are not accepted');
  return { type, adapterId: identifier(adapterId, 'adapterId') };
}

function event(item) {
  check(object(item) && Object.keys(item).length === 2 && 'name' in item && 'parameters' in item,
    'each event requires only name and parameters');
  const name = identifier(item.name, 'event name');
  check(Object.hasOwn(catalog, name), 'event name is not in the supported event catalog');
  check(Array.isArray(item.parameters), 'event parameters must be a list');
  const parameters = item.parameters.map(p => identifier(p, 'event parameter'));
  check(new Set(parameters).size === parameters.length, 'event parameters must not contain duplicates');
  const blocked = parameters.filter(p => sensitive.includes(p)).sort();
  check(!blocked.length, 'common personal or free-text event parameters are not allowed: ' + blocked.join(', '));
  const unknown = parameters.filter(p => !catalog[name].includes(p)).sort();
  check(!unknown.length, 'event parameters are not allowed for ' + name + ': ' + unknown.join(', '));
  return { name, parameters };
}

export function normalizeAnalytics(value) {
  check(object(value), 'analytics configuration must be a JSON object');
  const fields = ['schemaVersion', 'enabled', 'loadPolicy', 'environments', 'productionOrigins', 'providers', 'events'];
  const unknown = Object.keys(value).filter(k => !fields.includes(k)).sort();
  check(!unknown.length, 'unknown analytics fields: ' + unknown.join(', '));
  const { schemaVersion, enabled, loadPolicy, environments } = value;
  check(schemaVersion === 1, 'analytics schemaVersion 1 required');
  check(typeof enabled === 'boolean', 'enabled must be a boolean');
  check(['after-consent', 'immediate-approved'].includes(loadPolicy), 'loadPolicy must be after-consent or immediate-approved');
  check(Array.isArray(environments) && environments.length === 1 && environments[0] === 'production',
    'analytics environments must be exactly [production]');
  for (const key of ['productionOrigins', 'providers', 'events']) check(Array.isArray(value[key]), key + ' must be a list');
  const productionOrigins = value.productionOrigins.map(origin);
  check(new Set(productionOrigins).size === productionOrigins.length, 'productionOrigins must not contain duplicates');
  check(!enabled || productionOrigins.length, 'enabled analytics requires at least one production origin');
  const providers = value.providers.map(provider);
  const seen = new Set();
  for (const { type, adapterId } of providers) {
    const id = adapterId ? 'custom:' + adapterId : type;
    check(!seen.has(id), adapterId ? 'analytics providers must not contain duplicates' : 'only one ' + type + ' provider is supported per site');
    seen.add(id);
  }
  check(!enabled || providers.length, 'enabled analytics requires at least one provider');
  const events = value.events.map(event);
  check(new Set(events.map(e => e.name)).size === events.length, 'event names must not contain duplicates');
  if (seen.has('baidu-analytics')) {
    check(events.every(e => e.name !== 'page_view' || e.parameters.includes('page_path')),
      'Baidu page_view requires page_path in the event parameter allowlist');
  }
  return { schemaVersion, enabled, loadPolicy, environments, productionOrigins, providers, events };
}

export const initialAnalytics = () => normalizeAnalytics({ schemaVersion: 1, enabled: false,
  loadPolicy: 'after-consent', environments: ['production'], productionOrigins: [], providers: [], events: [] });
