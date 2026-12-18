import { normalizeAnalytics } from './analytics_config.mjs';
import { run, update } from './configure.mjs';

export function configure(root, proposed, apply = false) {
  const { status, changes, config: analyticsConfig } = update(root, '.harness/analytics.json', normalizeAnalytics, proposed, apply, true);
  return { status, changes, analyticsConfig, requestedEnabled: analyticsConfig.enabled, runtimeModified: false,
    runtimeIntegration: 'not-checked', eventsSentByCommand: false, providerDelivery: 'not-checked' };
}

if (import.meta.main) run('config', configure);
