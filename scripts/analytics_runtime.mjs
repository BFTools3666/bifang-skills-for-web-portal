// 只生成浏览器加载器，命令本身不加载远程脚本或发送事件。
import { normalizeAnalytics } from './analytics_config.mjs';
import { sha256 } from './io.mjs';

function js(value) {
  return JSON.stringify(value).replace(/[<>&\u2028\u2029]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}

export function renderRuntime(configuration) {
  const normalized = normalizeAnalytics(configuration);
  const { enabled, loadPolicy, productionOrigins } = normalized;
  // 禁用后公开产物不应包含备用跟踪 ID、生产域名和提供方端点。
  const config = enabled ? { enabled, loadPolicy, productionOrigins }
    : { enabled, loadPolicy: 'after-consent', productionOrigins: [] };
  const events = enabled ? Object.fromEntries(normalized.events.map(e => [e.name, e.parameters])) : {};
  const providers = enabled ? normalized.providers : [];
  const required = providers.some(p => p.type === 'baidu-analytics') ? { page_view: ['page_path'] } : {};
  const configurationId = sha256(js({ runtimeRevision: 2, configuration: config, events, providers, required }));
  const preflight = [], adapters = [], remotes = [], dispatch = [], consent = [];
  for (const [index, provider] of providers.entries()) {
    if (provider.type === 'google-analytics') {
      const variable = 'googleId' + index;
      const activeKey = js('google:' + index);
      const measurementId = js(provider.measurementId);
      preflight.push(`    if (typeof window.gtag !== "undefined" || typeof window.dataLayer !== "undefined") return providerFailure("google-runtime-already-present");`);
      remotes.push(`    const ${variable} = ${measurementId};
    window.dataLayer = [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("consent", "default", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: "denied" });
    window.gtag("consent", "update", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: "granted" });
    window["ga-disable-" + ${variable}] = false;
    window.gtag("js", new Date());
    window.gtag("config", ${variable}, { send_page_view: false, page_location: safePageLocation(), page_referrer: "", page_title: "" });
    ACTIVE_PROVIDERS[${activeKey}] = true;
    if (!loadScript("https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(${variable}))) return startupFailure("google-script-load-failed");`);
      dispatch.push(`    try {
      if (typeof window.gtag !== "function") throw new Error("gtag unavailable");
      const googleParameters = Object.assign({}, parameters, {
        page_location: safePageLocation(parameters.page_path),
        page_referrer: "", page_title: ""
      });
      window.gtag("event", name, googleParameters);
      dispatched = true;
    } catch (error) { providerFailure("google-event-failed"); }`);
      consent.push(`    if (ACTIVE_PROVIDERS[${activeKey}] === true) {
      try {
        window["ga-disable-" + ${measurementId}] = !granted;
        if (typeof window.gtag !== "function") throw new Error("gtag unavailable");
        window.gtag("consent", "update", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: granted ? "granted" : "denied" });
      } catch (error) {
        ok = false;
        providerFailure("google-consent-update-failed");
      }
    }`);
    } else if (provider.type === 'baidu-analytics') {
      const variable = 'baiduSiteId' + index;
      const activeKey = js('baidu:' + index);
      preflight.push(`    if (typeof window._hmt !== "undefined") return providerFailure("baidu-runtime-already-present");`);
      remotes.push(`    const ${variable} = ${js(provider.siteId)};
    window._hmt = [];
    window._hmt.push(["_setAutoPageview", false]);
    ACTIVE_PROVIDERS[${activeKey}] = true;
    if (!loadScript("https://hm.baidu.com/hm.js?" + encodeURIComponent(${variable}))) return startupFailure("baidu-script-load-failed");`);
      dispatch.push(`    try {
      if (!window._hmt || typeof window._hmt.push !== "function") throw new Error("_hmt unavailable");
      if (name === "page_view") {
        window._hmt.push(["_trackPageview", parameters.page_path]);
      } else {
        window._hmt.push(["_trackEvent", name, "harness", JSON.stringify(parameters)]);
      }
      dispatched = true;
    } catch (error) { providerFailure("baidu-event-failed"); }`);
    } else {
      const adapter = js(provider.adapterId);
      preflight.push(`    const candidateAdapter${index} = getAdapter(${adapter});
    if (!isCompleteAdapter(candidateAdapter${index})) return providerFailure("custom-adapter-unavailable:${provider.adapterId}");
    RESOLVED_ADAPTERS[${adapter}] = candidateAdapter${index};`);
      adapters.push(`    const adapter${index} = RESOLVED_ADAPTERS[${adapter}];
    ADAPTER_CONSENT[${adapter}] = true;
    if (!callAdapter(adapter${index}, "setConsent", [true])) return startupFailure("custom-consent-failed:${provider.adapterId}");
    if (!callAdapter(adapter${index}, "initialize", [])) return startupFailure("custom-initialize-failed:${provider.adapterId}");`);
      dispatch.push(`    const adapter${index} = RESOLVED_ADAPTERS[${adapter}];
    if (callAdapter(adapter${index}, "track", [name, Object.assign({}, parameters)])) dispatched = true;
    else providerFailure("custom-track-failed:${provider.adapterId}");`);
      consent.push(`    if (granted || ADAPTER_CONSENT[${adapter}] === true) {
      const adapter${index} = RESOLVED_ADAPTERS[${adapter}];
      if (granted) ADAPTER_CONSENT[${adapter}] = true;
      if (!callAdapter(adapter${index}, "setConsent", [granted])) {
        ok = false;
        providerFailure("custom-consent-update-failed:${provider.adapterId}");
      } else {
        ADAPTER_CONSENT[${adapter}] = granted;
      }
    }`);
    }
  }
  return Buffer.from(`/* Managed by the website Harness. Re-run integrate_analytics.mjs instead of editing. */
(function () {
  "use strict";

  const CONFIG = Object.freeze(${js(config)});
  const EVENT_RULES = Object.freeze(${js(events)});
  const REQUIRED_RULES = Object.freeze(${js(required)});
  const CONFIGURATION_ID = ${js(configurationId)};
  let existingRuntime;
  let existingRuntimePresent = false;
  try {
    existingRuntime = window.HarnessAnalytics;
    existingRuntimePresent = typeof existingRuntime !== "undefined";
  } catch (error) {
    existingRuntimePresent = true;
  }
  if (existingRuntimePresent) {
    let sameRuntime = false;
    try {
      const expectedKeys = ["configurationId", "managedVersion", "setConsent", "status", "track"];
      const actualKeys = Reflect.ownKeys(existingRuntime).slice().sort();
      sameRuntime = existingRuntime !== null && actualKeys.length === expectedKeys.length
        && actualKeys.every(function (key, index) { return key === expectedKeys[index]; })
        && existingRuntime.managedVersion === 1
        && existingRuntime.configurationId === CONFIGURATION_ID
        && typeof existingRuntime.setConsent === "function"
        && typeof existingRuntime.track === "function"
        && typeof existingRuntime.status === "function";
    } catch (error) {
      sameRuntime = false;
    }
    if (!sameRuntime) {
      try {
        window.HarnessAnalyticsConflict = Object.freeze({
          code: "managed-runtime-name-conflict",
          expectedConfigurationId: CONFIGURATION_ID
        });
      } catch (error) { /* The conflicting owner also blocked diagnostics. */ }
    }
    return;
  }

  const RESOLVED_ADAPTERS = Object.create(null);
  const ADAPTER_CONSENT = Object.create(null);
  const ACTIVE_PROVIDERS = Object.create(null);
  const INSERTED_SCRIPTS = [];
  let consentGranted = CONFIG.loadPolicy === "immediate-approved";
  let providersStarted = false;
  let startupFailed = false;
  let rollbackIncomplete = false;
  let providerError = null;
  let lastPagePath = null;
  let pageViewDispatching = false;

  function originAllowed() {
    try {
      return CONFIG.productionOrigins.indexOf(window.location.origin) !== -1;
    } catch (error) {
      return false;
    }
  }

  function canRun() {
    return CONFIG.enabled === true && originAllowed() && consentGranted === true;
  }

  function loadScript(source) {
    try {
      const script = document.createElement("script");
      script.async = true;
      script.src = source;
      script.referrerPolicy = "strict-origin-when-cross-origin";
      INSERTED_SCRIPTS.push(script);
      document.head.appendChild(script);
      return true;
    } catch (error) {
      return false;
    }
  }

  function removeInsertedScripts() {
    const pending = INSERTED_SCRIPTS.splice(0, INSERTED_SCRIPTS.length);
    const retained = [];
    let complete = true;
    pending.forEach(function (script) {
      let removed = false;
      if (script && script.parentNode && typeof script.parentNode.removeChild === "function") {
        try {
          script.parentNode.removeChild(script);
          removed = true;
        } catch (error) { /* Fall through to the element-level removal method. */ }
      }
      if (!removed && script && typeof script.remove === "function") {
        try {
          script.remove();
          removed = true;
        } catch (error) { /* Preserve the node for an explicit withdrawal retry. */ }
      }
      if (!removed) {
        complete = false;
        retained.push(script);
      }
    });
    retained.forEach(function (script) {
      INSERTED_SCRIPTS.push(script);
    });
    return complete;
  }

  function getAdapter(adapterId) {
    try {
      const registry = window.HarnessAnalyticsAdapters;
      if (!registry || typeof registry !== "object") return null;
      if (!Object.prototype.hasOwnProperty.call(registry, adapterId)) return null;
      const adapter = registry[adapterId];
      return adapter && typeof adapter === "object" ? adapter : null;
    } catch (error) {
      return null;
    }
  }

  function isCompleteAdapter(adapter) {
    try {
      return !!adapter && ["setConsent", "initialize", "track"].every(function (method) {
        return typeof adapter[method] === "function" && !isUnsupportedAdapterMethod(adapter[method]);
      });
    } catch (error) {
      return false;
    }
  }

  function isUnsupportedAdapterMethod(callback) {
    try {
      const tag = Object.prototype.toString.call(callback);
      const constructorName = callback.constructor && callback.constructor.name;
      return tag === "[object AsyncFunction]"
        || tag === "[object GeneratorFunction]"
        || tag === "[object AsyncGeneratorFunction]"
        || constructorName === "AsyncFunction"
        || constructorName === "GeneratorFunction"
        || constructorName === "AsyncGeneratorFunction";
    } catch (error) {
      return true;
    }
  }

  function callAdapter(adapter, method, argumentsList) {
    try {
      if (!adapter) return false;
      const callback = adapter[method];
      if (typeof callback !== "function" || isUnsupportedAdapterMethod(callback)) return false;
      const result = callback.apply(adapter, argumentsList);
      if (result === false) return false;
      if (result !== null && (typeof result === "object" || typeof result === "function")
          && typeof result.then === "function") {
        try {
          if (typeof result.catch === "function") result.catch(function () {});
          else result.then(undefined, function () {});
        } catch (error) { /* Unsupported thenables remain a synchronous failure. */ }
        return false;
      }
      return true;
    } catch (error) {
      return false;
    }
  }

  function providerFailure(code) {
    if (providerError === null) providerError = code;
    return false;
  }

  function prepareProviders() {
${preflight.join('\n') || '    // No provider preflight is required.'}
    return true;
  }

  function updateProviderConsent(granted, preserveError) {
    if (!preserveError) providerError = null;
    let ok = true;
${consent.join('\n') || '    // No provider-specific consent update is required.'}
    return ok;
  }

  function startupFailure(code) {
    providerError = code;
    const consentRolledBack = updateProviderConsent(false, true);
    const scriptsRemoved = removeInsertedScripts();
    rollbackIncomplete = !consentRolledBack || !scriptsRemoved;
    consentGranted = false;
    providersStarted = false;
    startupFailed = true;
    return false;
  }

  function startProviders() {
    if (!canRun() || providersStarted || startupFailed) return false;
    providerError = null;
    if (!prepareProviders()) return false;
${adapters.join('\n') || '    // No custom adapters are configured.'}
${remotes.join('\n') || '    // No remote providers are configured.'}
    providersStarted = true;
    rollbackIncomplete = false;
    // 每个文档只在首次成功启动后尝试首屏统计，不缓存拒绝期间的浏览。
    const path = currentPagePath();
    if (path !== null) track("page_view", { page_path: path });
    return true;
  }

  function validEventValue(key, value) {
    if (typeof value !== "string" || value.length === 0) return false;
    if (key === "page_path") {
      if (value.length > 1024 || !/^\\/(?!\\/)(?:[A-Za-z0-9._~-]+\\/)*[A-Za-z0-9._~-]*$/.test(value)) return false;
      return value.split("/").slice(1).every(function (part) { return part !== "." && part !== ".."; });
    }
    if (key === "language") {
      return value.length <= 35 && /^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$/.test(value);
    }
    return value.length <= 64 && /^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(value);
  }

  function currentPagePath() {
    // 只读 pathname；不拼接 href、query、hash、标题或来源页面。
    try {
      const path = window.location.pathname;
      return validEventValue("page_path", path) ? path : null;
    } catch (error) {
      return null;
    }
  }

  function safePageLocation(path) {
    const safePath = validEventValue("page_path", path) ? path : currentPagePath();
    return window.location.origin + (safePath || "/");
  }

  function snapshotParameters(name, parameters) {
    const allowed = EVENT_RULES[name];
    const required = REQUIRED_RULES[name] || [];
    if (!Array.isArray(allowed) || !parameters || Array.isArray(parameters)
        || typeof parameters !== "object") return null;
    let keys;
    try { keys = Object.keys(parameters); } catch (error) { return null; }
    if (!required.every(function (key) {
      return keys.indexOf(key) !== -1;
    })) return null;
    const snapshot = Object.create(null);
    try {
      for (const key of keys) {
        const value = parameters[key];
        if (allowed.indexOf(key) === -1 || !validEventValue(key, value)) return null;
        snapshot[key] = value;
      }
    } catch (error) {
      return null;
    }
    return Object.freeze(snapshot);
  }

  function track(name, parameters) {
    parameters = parameters || {};
    if (!canRun() || !providersStarted) return false;
    parameters = snapshotParameters(name, parameters);
    if (parameters === null) return false;
    const pagePath = name === "page_view" ? parameters.page_path : null;
    if (name === "page_view" && (pageViewDispatching
        || (typeof pagePath === "string" && pagePath === lastPagePath))) return false;
    if (name === "page_view") pageViewDispatching = true;
    providerError = null;
    let dispatched = false;
${dispatch.join('\n') || '    // No providers are configured.'}
    if (name === "page_view") {
      if (dispatched && typeof pagePath === "string") lastPagePath = pagePath;
      pageViewDispatching = false;
    }
    return dispatched;
  }

  function hasProviderActivity() {
    return Object.keys(ACTIVE_PROVIDERS).some(function (key) {
      return ACTIVE_PROVIDERS[key] === true;
    }) || Object.keys(ADAPTER_CONSENT).some(function (key) {
      return ADAPTER_CONSENT[key] === true;
    });
  }

  function setConsent(granted) {
    if (typeof granted !== "boolean") return false;
    if (!granted) {
      const shouldUpdate = providersStarted || startupFailed || hasProviderActivity();
      consentGranted = false;
      if (!shouldUpdate) {
        providerError = null;
        rollbackIncomplete = false;
        return true;
      }
      const updated = updateProviderConsent(false, false);
      const shouldRemoveScripts = startupFailed || rollbackIncomplete || !updated;
      const scriptsRemoved = shouldRemoveScripts ? removeInsertedScripts() : true;
      rollbackIncomplete = !updated || !scriptsRemoved;
      if (!updated || !scriptsRemoved) {
        startupFailed = true;
      }
      return updated && scriptsRemoved;
    }
    if (startupFailed) return providerFailure("provider-startup-requires-page-reload");
    if (!providersStarted) {
      consentGranted = true;
      if (!startProviders()) {
        consentGranted = false;
        return false;
      }
      return true;
    }
    if (consentGranted) return true;
    consentGranted = true;
    if (!updateProviderConsent(true, false)) {
      consentGranted = false;
      const consentRolledBack = updateProviderConsent(false, true);
      const scriptsRemoved = removeInsertedScripts();
      rollbackIncomplete = !consentRolledBack || !scriptsRemoved;
      startupFailed = true;
      return false;
    }
    rollbackIncomplete = false;
    return true;
  }

  window.HarnessAnalytics = Object.freeze({
    managedVersion: 1,
    configurationId: CONFIGURATION_ID,
    setConsent: setConsent,
    track: track,
    status: function () {
      return Object.freeze({
        enabled: CONFIG.enabled,
        originAllowed: originAllowed(),
        consentGranted: consentGranted,
        providersStarted: providersStarted,
        startupFailed: startupFailed,
        rollbackIncomplete: rollbackIncomplete,
        providerError: providerError
      });
    }
  });

  if (consentGranted && !startProviders()) consentGranted = false;
})();
`);
}
