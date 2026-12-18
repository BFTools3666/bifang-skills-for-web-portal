import path from 'node:path';
import { check, object } from './io.mjs';
import { normalizeProfile } from './site_profile.mjs';
import { run, update } from './configure.mjs';

function configured(value, before) {
  const profile = normalizeProfile(object(value) ? { siteType: before.siteType, ...value } : value);
  check(profile.status === 'configured', 'configure requires a complete configured profile');
  return profile;
}

export function configure(root, proposed, apply = false) {
  const { status, changes, config: siteProfile } = update(root, '.harness/site-profile.json', configured, proposed, apply);
  return { status, changes, siteProfile,
    contentTemplate: path.resolve(root, 'templates/content-structures', siteProfile.templateId + '.md'),
    websiteRuntime: 'not-tested', content: 'not-written' };
}

if (import.meta.main) run('profile', configure);
