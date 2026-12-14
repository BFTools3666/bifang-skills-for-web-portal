/* 无依赖的非模态移动导航。普通文案、FAQ、列表不依赖本脚本。 */
(() => {
  "use strict";

  function enhanceNavigation(nav) {
    if (nav.dataset.enhanced === "true") return;
    const toggle = nav.querySelector("[data-wh-nav-toggle]");
    const panelId = toggle && toggle.getAttribute("aria-controls");
    const panel = panelId && document.getElementById(panelId);
    if (!toggle || !panel || !nav.contains(panel)) return;
    // 样式缺失时保留可阅读导航，不建立不可见或不一致的折叠状态。
    function collapsedLayout() {
      return getComputedStyle(nav).getPropertyValue("--wh-nav-collapsed").trim();
    }
    if (!["0", "1"].includes(collapsedLayout())) return;
    let collapsed = false;
    let open = false;
    let frame = 0;
    const label = toggle.querySelector("[data-wh-nav-label]");
    const openLabel = label && label.getAttribute("data-open-label");
    const closeLabel = label && label.getAttribute("data-close-label");
    // 只更新明确提供完整译文的专用文字节点，兼容旧按钮并保留图标与其他子节点。
    const hasLabels = openLabel && openLabel.trim() && closeLabel && closeLabel.trim();

    function setOpen(next, restoreFocus = false) {
      open = collapsed && next;
      panel.hidden = collapsed && !open;
      toggle.setAttribute("aria-expanded", String(open));
      if (hasLabels) label.textContent = open ? closeLabel : openLabel;
      if (restoreFocus && collapsed) toggle.focus({ preventScroll: true });
    }

    function syncLayout() {
      frame = 0;
      const nextCollapsed = collapsedLayout() === "1";
      if (nextCollapsed === collapsed) return;
      const focusInPanel = panel.contains(document.activeElement);
      const focusOnToggle = document.activeElement === toggle;
      collapsed = nextCollapsed;
      setOpen(false, collapsed && focusInPanel);
      if (!collapsed && focusOnToggle) {
        const firstLink = panel.querySelector("a[href], button:not([disabled])");
        if (firstLink) firstLink.focus({ preventScroll: true });
      }
    }

    nav.dataset.enhanced = "true";
    toggle.hidden = false;
    syncLayout();
    // 桌面初始化无需发生布局切换，也要使 aria 状态确定且面板可见。
    setOpen(false);
    toggle.addEventListener("click", () => setOpen(!open));
    nav.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && collapsed && open) {
        event.preventDefault();
        setOpen(false, true);
      }
    });

    panel.addEventListener("click", (event) => {
      const link = event.target.closest("a[href]");
      if (!link || event.defaultPrevented || event.button !== 0 ||
          event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
          !collapsed || !open) return;
      const destination = new URL(link.href, location.href);
      let target = null;
      if (destination.origin === location.origin &&
          destination.pathname === location.pathname &&
          destination.search === location.search && destination.hash) {
        try { target = document.getElementById(decodeURIComponent(destination.hash.slice(1))); }
        catch { /* 无效编码按浏览器默认链接处理，不阻断导航。 */ }
      }
      setOpen(false, !target || panel.contains(target));
      // 同页锚点既保持浏览器默认滚动，又不把焦点留在已折叠的导航里。
      if (target && !panel.contains(target)) {
        const addedTabindex = !target.hasAttribute("tabindex");
        if (addedTabindex) target.setAttribute("tabindex", "-1");
        target.focus({ preventScroll: true });
        if (addedTabindex) target.addEventListener("blur", () => {
          if (target.getAttribute("tabindex") === "-1") target.removeAttribute("tabindex");
        }, { once: true });
      }
    });

    document.addEventListener("pointerdown", (event) => {
      if (collapsed && open && !nav.contains(event.target)) {
        setOpen(false, panel.contains(document.activeElement));
      }
    });
    nav.addEventListener("focusout", (event) => {
      // focusout 内的微任务可能早于新目标获得焦点；先识别内部转移，再等下一任务。
      if (event.relatedTarget && nav.contains(event.relatedTarget)) return;
      setTimeout(() => {
        if (collapsed && open && !nav.contains(document.activeElement)) setOpen(false);
      }, 0);
    });
    window.addEventListener("resize", () => {
      if (!frame) frame = requestAnimationFrame(syncLayout);
    }, { passive: true });
    // 不设 body overflow、position 或滚动锁，开关和跨断点均保持原滚动位置。
  }

  // 原生 details 保证无 JS 仍可选择语言；增强只补 Escape、外部点击和焦点离开。
  function enhanceLanguagePicker(picker) {
    const summary = picker.querySelector("summary");
    if (!summary || picker.dataset.languageEnhanced === "true") return;
    picker.dataset.languageEnhanced = "true";
    picker.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && picker.open) {
        event.preventDefault();
        event.stopPropagation(); // 先关闭语言列表，不同时关闭父级移动导航。
        picker.open = false;
        summary.focus({ preventScroll: true });
      }
    });
    document.addEventListener("pointerdown", (event) => {
      if (picker.open && !picker.contains(event.target)) {
        const focused = picker.contains(document.activeElement);
        picker.open = false;
        if (focused) summary.focus({ preventScroll: true });
      }
    });
    picker.addEventListener("focusout", (event) => {
      if (event.relatedTarget && picker.contains(event.relatedTarget)) return;
      setTimeout(() => {
        if (!picker.contains(document.activeElement)) picker.open = false;
      }, 0);
    });
    picker.addEventListener("click", (event) => {
      if (event.target.closest("a[href]") && !event.defaultPrevented &&
          event.button === 0 && !event.ctrlKey && !event.metaKey &&
          !event.shiftKey && !event.altKey) picker.open = false;
    });
  }

  function start() {
    document.querySelectorAll("[data-wh-nav]").forEach(enhanceNavigation);
    document.querySelectorAll("[data-wh-language]").forEach(enhanceLanguagePicker);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();
})();
