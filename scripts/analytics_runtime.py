"""从规范化分析配置生成受管浏览器加载器，不执行网络请求。"""

from __future__ import annotations

import hashlib
import json

from analytics_config import EVENT_CATALOG, normalize_analytics


def _javascript_json(value: object) -> str:
    """生成可嵌入 JavaScript 的 JSON，并转义 HTML 敏感字符。"""
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def render_runtime(configuration: dict) -> bytes:
    """生成失败关闭的提供方中立运行时；关闭配置不包含提供方 ID 或远程 URL。"""
    configuration = normalize_analytics(configuration)
    enabled = configuration["enabled"]
    if enabled:
        runtime_configuration = {
            "enabled": True,
            "loadPolicy": configuration["loadPolicy"],
            "productionOrigins": configuration["productionOrigins"],
        }
        event_rules = {event["name"]: event["parameters"] for event in configuration["events"]}
        providers = configuration["providers"]
    else:
        # 关闭状态只安装本地 API，不把备用 Tracking ID 或提供方端点带入公开产物。
        runtime_configuration = {"enabled": False, "loadPolicy": "after-consent",
                                 "productionOrigins": []}
        event_rules = {}
        providers = []

    required_rules: dict[str, list[str]] = {}
    if any(provider["type"] == "baidu-analytics" for provider in providers):
        required_rules["page_view"] = ["page_path"]
    identity_value = {
        "runtimeRevision": 2,
        "configuration": runtime_configuration,
        "events": event_rules,
        "providers": providers,
        "required": required_rules,
    }
    configuration_id = hashlib.sha256(
        _javascript_json(identity_value).encode("utf-8")
    ).hexdigest()

    preflight_checks: list[str] = []
    adapter_starts: list[str] = []
    remote_starts: list[str] = []
    dispatches: list[str] = []
    consent_updates: list[str] = []
    for index, provider in enumerate(providers):
        provider_type = provider["type"]
        if provider_type == "google-analytics":
            variable = f"googleId{index}"
            active_key = _javascript_json(f"google:{index}")
            measurement_id = _javascript_json(provider["measurementId"])
            preflight_checks.append(
                "    if (typeof window.gtag !== \"undefined\" || typeof window.dataLayer !== \"undefined\") "
                "return providerFailure(\"google-runtime-already-present\");"
            )
            remote_starts.extend([
                f"    const {variable} = {measurement_id};",
                "    window.dataLayer = [];",
                "    window.gtag = function () { window.dataLayer.push(arguments); };",
                "    window.gtag(\"consent\", \"default\", { ad_storage: \"denied\", "
                "ad_user_data: \"denied\", ad_personalization: \"denied\", "
                "analytics_storage: \"denied\" });",
                "    window.gtag(\"consent\", \"update\", { ad_storage: \"denied\", "
                "ad_user_data: \"denied\", ad_personalization: \"denied\", "
                "analytics_storage: \"granted\" });",
                f"    window[\"ga-disable-\" + {variable}] = false;",
                "    window.gtag(\"js\", new Date());",
                f"    window.gtag(\"config\", {variable}, {{ send_page_view: false, "
                "page_location: safePageLocation(), page_referrer: \"\", page_title: \"\" });",
                f"    ACTIVE_PROVIDERS[{active_key}] = true;",
                f"    if (!loadScript(\"https://www.googletagmanager.com/gtag/js?id=\" + "
                f"encodeURIComponent({variable}))) return startupFailure(\"google-script-load-failed\");",
            ])
            dispatches.extend([
                "    try {",
                "      if (typeof window.gtag !== \"function\") throw new Error(\"gtag unavailable\");",
                "      const googleParameters = Object.assign({}, parameters, {",
                "        page_location: safePageLocation(parameters.page_path),",
                "        page_referrer: \"\", page_title: \"\"",
                "      });",
                "      window.gtag(\"event\", name, googleParameters);",
                "      dispatched = true;",
                "    } catch (error) { providerFailure(\"google-event-failed\"); }",
            ])
            consent_updates.extend([
                f"    if (ACTIVE_PROVIDERS[{active_key}] === true) {{",
                "      try {",
                f"        window[\"ga-disable-\" + {measurement_id}] = !granted;",
                "        if (typeof window.gtag !== \"function\") throw new Error(\"gtag unavailable\");",
                "        window.gtag(\"consent\", \"update\", { ad_storage: \"denied\", "
                "ad_user_data: \"denied\", ad_personalization: \"denied\", "
                "analytics_storage: granted ? \"granted\" : \"denied\" });",
                "      } catch (error) {",
                "        ok = false;",
                "        providerFailure(\"google-consent-update-failed\");",
                "      }",
                "    }",
            ])
        elif provider_type == "baidu-analytics":
            variable = f"baiduSiteId{index}"
            active_key = _javascript_json(f"baidu:{index}")
            preflight_checks.append(
                "    if (typeof window._hmt !== \"undefined\") "
                "return providerFailure(\"baidu-runtime-already-present\");"
            )
            remote_starts.extend([
                f"    const {variable} = {_javascript_json(provider['siteId'])};",
                "    window._hmt = [];",
                "    window._hmt.push([\"_setAutoPageview\", false]);",
                f"    ACTIVE_PROVIDERS[{active_key}] = true;",
                f"    if (!loadScript(\"https://hm.baidu.com/hm.js?\" + encodeURIComponent({variable}))) "
                "return startupFailure(\"baidu-script-load-failed\");",
            ])
            dispatches.extend([
                "    try {",
                "      if (!window._hmt || typeof window._hmt.push !== \"function\") "
                "throw new Error(\"_hmt unavailable\");",
                "      if (name === \"page_view\") {",
                "        window._hmt.push([\"_trackPageview\", parameters.page_path]);",
                "      } else {",
                "        window._hmt.push([\"_trackEvent\", name, \"harness\", JSON.stringify(parameters)]);",
                "      }",
                "      dispatched = true;",
                "    } catch (error) { providerFailure(\"baidu-event-failed\"); }",
            ])
        else:
            adapter = _javascript_json(provider["adapterId"])
            preflight_checks.extend([
                f"    const candidateAdapter{index} = getAdapter({adapter});",
                f"    if (!isCompleteAdapter(candidateAdapter{index})) "
                f"return providerFailure(\"custom-adapter-unavailable:{provider['adapterId']}\");",
                f"    RESOLVED_ADAPTERS[{adapter}] = candidateAdapter{index};",
            ])
            adapter_starts.extend([
                f"    const adapter{index} = RESOLVED_ADAPTERS[{adapter}];",
                f"    ADAPTER_CONSENT[{adapter}] = true;",
                f"    if (!callAdapter(adapter{index}, \"setConsent\", [true])) "
                f"return startupFailure(\"custom-consent-failed:{provider['adapterId']}\");",
                f"    if (!callAdapter(adapter{index}, \"initialize\", [])) "
                f"return startupFailure(\"custom-initialize-failed:{provider['adapterId']}\");",
            ])
            dispatches.extend([
                f"    const adapter{index} = RESOLVED_ADAPTERS[{adapter}];",
                f"    if (callAdapter(adapter{index}, \"track\", "
                f"[name, Object.assign({{}}, parameters)])) dispatched = true;",
                f"    else providerFailure(\"custom-track-failed:{provider['adapterId']}\");",
            ])
            consent_updates.extend([
                f"    if (granted || ADAPTER_CONSENT[{adapter}] === true) {{",
                f"      const adapter{index} = RESOLVED_ADAPTERS[{adapter}];",
                f"      if (granted) ADAPTER_CONSENT[{adapter}] = true;",
                f"      if (!callAdapter(adapter{index}, \"setConsent\", [granted])) {{",
                "        ok = false;",
                f"        providerFailure(\"custom-consent-update-failed:{provider['adapterId']}\");",
                "      } else {",
                f"        ADAPTER_CONSENT[{adapter}] = granted;",
                "      }",
                "    }",
            ])

    preflight_body = ("\n".join(preflight_checks) if preflight_checks
                      else "    // No provider preflight is required.")
    adapter_start_body = ("\n".join(adapter_starts) if adapter_starts
                          else "    // No custom adapters are configured.")
    remote_start_body = ("\n".join(remote_starts) if remote_starts
                         else "    // No remote providers are configured.")
    dispatch_body = "\n".join(dispatches) if dispatches else "    // No providers are configured."
    consent_body = ("\n".join(consent_updates) if consent_updates
                    else "    // No provider-specific consent update is required.")

    source = f'''/* Managed by the website Harness. Re-run integrate_analytics.py instead of editing. */
(function () {{
  "use strict";

  const CONFIG = Object.freeze({_javascript_json(runtime_configuration)});
  const EVENT_RULES = Object.freeze({_javascript_json(event_rules)});
  const REQUIRED_RULES = Object.freeze({_javascript_json(required_rules)});
  const CONFIGURATION_ID = {_javascript_json(configuration_id)};
  let existingRuntime;
  let existingRuntimePresent = false;
  try {{
    existingRuntime = window.HarnessAnalytics;
    existingRuntimePresent = typeof existingRuntime !== "undefined";
  }} catch (error) {{
    existingRuntimePresent = true;
  }}
  if (existingRuntimePresent) {{
    let sameRuntime = false;
    try {{
      const expectedKeys = ["configurationId", "managedVersion", "setConsent", "status", "track"];
      const actualKeys = Reflect.ownKeys(existingRuntime).slice().sort();
      sameRuntime = existingRuntime !== null && actualKeys.length === expectedKeys.length
        && actualKeys.every(function (key, index) {{ return key === expectedKeys[index]; }})
        && existingRuntime.managedVersion === 1
        && existingRuntime.configurationId === CONFIGURATION_ID
        && typeof existingRuntime.setConsent === "function"
        && typeof existingRuntime.track === "function"
        && typeof existingRuntime.status === "function";
    }} catch (error) {{
      sameRuntime = false;
    }}
    if (!sameRuntime) {{
      try {{
        window.HarnessAnalyticsConflict = Object.freeze({{
          code: "managed-runtime-name-conflict",
          expectedConfigurationId: CONFIGURATION_ID
        }});
      }} catch (error) {{ /* The conflicting owner also blocked diagnostics. */ }}
    }}
    return;
  }}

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

  function originAllowed() {{
    try {{
      return CONFIG.productionOrigins.indexOf(window.location.origin) !== -1;
    }} catch (error) {{
      return false;
    }}
  }}

  function canRun() {{
    return CONFIG.enabled === true && originAllowed() && consentGranted === true;
  }}

  function loadScript(source) {{
    try {{
      const script = document.createElement("script");
      script.async = true;
      script.src = source;
      script.referrerPolicy = "strict-origin-when-cross-origin";
      INSERTED_SCRIPTS.push(script);
      document.head.appendChild(script);
      return true;
    }} catch (error) {{
      return false;
    }}
  }}

  function removeInsertedScripts() {{
    const pending = INSERTED_SCRIPTS.splice(0, INSERTED_SCRIPTS.length);
    const retained = [];
    let complete = true;
    pending.forEach(function (script) {{
      let removed = false;
      if (script && script.parentNode && typeof script.parentNode.removeChild === "function") {{
        try {{
          script.parentNode.removeChild(script);
          removed = true;
        }} catch (error) {{ /* Fall through to the element-level removal method. */ }}
      }}
      if (!removed && script && typeof script.remove === "function") {{
        try {{
          script.remove();
          removed = true;
        }} catch (error) {{ /* Preserve the node for an explicit withdrawal retry. */ }}
      }}
      if (!removed) {{
        complete = false;
        retained.push(script);
      }}
    }});
    retained.forEach(function (script) {{
      INSERTED_SCRIPTS.push(script);
    }});
    return complete;
  }}

  function getAdapter(adapterId) {{
    try {{
      const registry = window.HarnessAnalyticsAdapters;
      if (!registry || typeof registry !== "object") return null;
      if (!Object.prototype.hasOwnProperty.call(registry, adapterId)) return null;
      const adapter = registry[adapterId];
      return adapter && typeof adapter === "object" ? adapter : null;
    }} catch (error) {{
      return null;
    }}
  }}

  function isCompleteAdapter(adapter) {{
    try {{
      return !!adapter && ["setConsent", "initialize", "track"].every(function (method) {{
        return typeof adapter[method] === "function" && !isUnsupportedAdapterMethod(adapter[method]);
      }});
    }} catch (error) {{
      return false;
    }}
  }}

  function isUnsupportedAdapterMethod(callback) {{
    try {{
      const tag = Object.prototype.toString.call(callback);
      const constructorName = callback.constructor && callback.constructor.name;
      return tag === "[object AsyncFunction]"
        || tag === "[object GeneratorFunction]"
        || tag === "[object AsyncGeneratorFunction]"
        || constructorName === "AsyncFunction"
        || constructorName === "GeneratorFunction"
        || constructorName === "AsyncGeneratorFunction";
    }} catch (error) {{
      return true;
    }}
  }}

  function callAdapter(adapter, method, argumentsList) {{
    try {{
      if (!adapter) return false;
      const callback = adapter[method];
      if (typeof callback !== "function" || isUnsupportedAdapterMethod(callback)) return false;
      const result = callback.apply(adapter, argumentsList);
      if (result === false) return false;
      if (result !== null && (typeof result === "object" || typeof result === "function")
          && typeof result.then === "function") {{
        try {{
          if (typeof result.catch === "function") result.catch(function () {{}});
          else result.then(undefined, function () {{}});
        }} catch (error) {{ /* Unsupported thenables remain a synchronous failure. */ }}
        return false;
      }}
      return true;
    }} catch (error) {{
      return false;
    }}
  }}

  function providerFailure(code) {{
    if (providerError === null) providerError = code;
    return false;
  }}

  function prepareProviders() {{
{preflight_body}
    return true;
  }}

  function updateProviderConsent(granted, preserveError) {{
    if (!preserveError) providerError = null;
    let ok = true;
{consent_body}
    return ok;
  }}

  function startupFailure(code) {{
    providerError = code;
    const consentRolledBack = updateProviderConsent(false, true);
    const scriptsRemoved = removeInsertedScripts();
    rollbackIncomplete = !consentRolledBack || !scriptsRemoved;
    consentGranted = false;
    providersStarted = false;
    startupFailed = true;
    return false;
  }}

  function startProviders() {{
    if (!canRun() || providersStarted || startupFailed) return false;
    providerError = null;
    if (!prepareProviders()) return false;
{adapter_start_body}
{remote_start_body}
    providersStarted = true;
    rollbackIncomplete = false;
    // 每个文档只在首次成功启动后尝试首屏统计，不缓存拒绝期间的浏览。
    const path = currentPagePath();
    if (path !== null) track("page_view", {{ page_path: path }});
    return true;
  }}

  function validEventValue(key, value) {{
    if (typeof value !== "string" || value.length === 0) return false;
    if (key === "page_path") {{
      if (value.length > 1024 || !/^\\/(?!\\/)(?:[A-Za-z0-9._~-]+\\/)*[A-Za-z0-9._~-]*$/.test(value)) return false;
      return value.split("/").slice(1).every(function (part) {{ return part !== "." && part !== ".."; }});
    }}
    if (key === "language") {{
      return value.length <= 35 && /^[A-Za-z]{{2,3}}(?:-[A-Za-z0-9]{{2,8}})*$/.test(value);
    }}
    return value.length <= 64 && /^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(value);
  }}

  function currentPagePath() {{
    // 只读 pathname；不拼接 href、query、hash、标题或来源页面。
    try {{
      const path = window.location.pathname;
      return validEventValue("page_path", path) ? path : null;
    }} catch (error) {{
      return null;
    }}
  }}

  function safePageLocation(path) {{
    const safePath = validEventValue("page_path", path) ? path : currentPagePath();
    return window.location.origin + (safePath || "/");
  }}

  function snapshotParameters(name, parameters) {{
    const allowed = EVENT_RULES[name];
    const required = REQUIRED_RULES[name] || [];
    if (!Array.isArray(allowed) || !parameters || Array.isArray(parameters)
        || typeof parameters !== "object") return null;
    let keys;
    try {{ keys = Object.keys(parameters); }} catch (error) {{ return null; }}
    if (!required.every(function (key) {{
      return keys.indexOf(key) !== -1;
    }})) return null;
    const snapshot = Object.create(null);
    try {{
      for (const key of keys) {{
        const value = parameters[key];
        if (allowed.indexOf(key) === -1 || !validEventValue(key, value)) return null;
        snapshot[key] = value;
      }}
    }} catch (error) {{
      return null;
    }}
    return Object.freeze(snapshot);
  }}

  function track(name, parameters) {{
    parameters = parameters || {{}};
    if (!canRun() || !providersStarted) return false;
    parameters = snapshotParameters(name, parameters);
    if (parameters === null) return false;
    const pagePath = name === "page_view" ? parameters.page_path : null;
    if (name === "page_view" && (pageViewDispatching
        || (typeof pagePath === "string" && pagePath === lastPagePath))) return false;
    if (name === "page_view") pageViewDispatching = true;
    providerError = null;
    let dispatched = false;
{dispatch_body}
    if (name === "page_view") {{
      if (dispatched && typeof pagePath === "string") lastPagePath = pagePath;
      pageViewDispatching = false;
    }}
    return dispatched;
  }}

  function hasProviderActivity() {{
    return Object.keys(ACTIVE_PROVIDERS).some(function (key) {{
      return ACTIVE_PROVIDERS[key] === true;
    }}) || Object.keys(ADAPTER_CONSENT).some(function (key) {{
      return ADAPTER_CONSENT[key] === true;
    }});
  }}

  function setConsent(granted) {{
    if (typeof granted !== "boolean") return false;
    if (!granted) {{
      const shouldUpdate = providersStarted || startupFailed || hasProviderActivity();
      consentGranted = false;
      if (!shouldUpdate) {{
        providerError = null;
        rollbackIncomplete = false;
        return true;
      }}
      const updated = updateProviderConsent(false, false);
      const shouldRemoveScripts = startupFailed || rollbackIncomplete || !updated;
      const scriptsRemoved = shouldRemoveScripts ? removeInsertedScripts() : true;
      rollbackIncomplete = !updated || !scriptsRemoved;
      if (!updated || !scriptsRemoved) {{
        startupFailed = true;
      }}
      return updated && scriptsRemoved;
    }}
    if (startupFailed) return providerFailure("provider-startup-requires-page-reload");
    if (!providersStarted) {{
      consentGranted = true;
      if (!startProviders()) {{
        consentGranted = false;
        return false;
      }}
      return true;
    }}
    if (consentGranted) return true;
    consentGranted = true;
    if (!updateProviderConsent(true, false)) {{
      consentGranted = false;
      const consentRolledBack = updateProviderConsent(false, true);
      const scriptsRemoved = removeInsertedScripts();
      rollbackIncomplete = !consentRolledBack || !scriptsRemoved;
      startupFailed = true;
      return false;
    }}
    rollbackIncomplete = false;
    return true;
  }}

  window.HarnessAnalytics = Object.freeze({{
    managedVersion: 1,
    configurationId: CONFIGURATION_ID,
    setConsent: setConsent,
    track: track,
    status: function () {{
      return Object.freeze({{
        enabled: CONFIG.enabled,
        originAllowed: originAllowed(),
        consentGranted: consentGranted,
        providersStarted: providersStarted,
        startupFailed: startupFailed,
        rollbackIncomplete: rollbackIncomplete,
        providerError: providerError
      }});
    }}
  }});

  if (consentGranted && !startProviders()) consentGranted = false;
}})();
'''
    return source.encode("utf-8")


def supported_event_catalog() -> dict[str, tuple[str, ...]]:
    """向测试与接入层公开同一固定事件目录的只读形状。"""
    return {name: tuple(sorted(parameters)) for name, parameters in EVENT_CATALOG.items()}
