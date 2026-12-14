/* 渐进增强：完整 HTML 是内容源，无 JS 仍可阅读与进入详情，不发送网络请求。 */
(() => {
  "use strict";
  function enhance(root) {
    const api = window.WhCollection;
    if (!api || root.dataset.collectionEnhanced) return;
    const id = root.dataset.whCollection;
    const size = Number(root.dataset.pageSize || 12);
    const form = root.querySelector("[data-collection-form]");
    const status = root.querySelector("[data-collection-status]");
    const empty = root.querySelector("[data-collection-empty]");
    const pager = root.querySelector("[data-collection-pages]");
    const heading = root.querySelector("[data-collection-heading]");
    if (!form || !status || !empty || !pager || !heading) return;
    const fields = ["q", "category", "tag"].map((name) => form.elements.namedItem(name));
    if (!fields[0]) return; // 搜索必备；精简版没有分类/标签控件。
    root.querySelectorAll(".wh-collection-card img").forEach(img => {
      function fallback() {
        const block = document.createElement("span");
        block.className = "wh-missing-cover";
        block.setAttribute("aria-hidden", "true");
        img.replaceWith(block);
      }
      img.addEventListener("error", fallback, {once:true});
      if (img.complete && img.naturalWidth === 0) fallback();
    });
    let items;
    try {
      items = [...root.querySelectorAll("[data-collection-item]")].map((node) => ({
        id: node.dataset.itemId, category: node.dataset.category || "",
        tags: JSON.parse(node.dataset.tags || "[]"), text: node.textContent, node
      }));
      if (items.some((item) => !item.id || !Array.isArray(item.tags) ||
          item.tags.some((tag) => typeof tag !== "string")) ||
          new Set(items.map((item) => item.id)).size !== items.length) return;
      api.read(new URL(location.href), id);
      api.select(items, { q: "", category: "", tag: "", page: 1 }, size);
    } catch { return; } // 无效标记保留完整内容，不把错误伪装成零结果。
    if (!root.dataset.summary || !root.dataset.pageLabel) return;
    function render(state, mode = "replace", focus = false) {
      state = { ...state };
      // 未知分类/标签不应形成界面无法显示的隐藏筛选条件。
      ["category", "tag"].forEach((name, index) => {
        const field = fields[index + 1];
        if (!field || ![...field.options].some((option) => option.value === state[name])) state[name] = "";
      });
      const result = api.select(items, state, size);
      state = { ...state, page: result.page };
      const url = api.write(new URL(location.href), id, state);
      if (mode && url.href !== location.href) {
        try { history[mode === "push" ? "pushState" : "replaceState"](null, "", url); }
        catch { /* 限制 history 的宿主仍可使用本页筛选。 */ }
      }
      fields.forEach((field, index) => { if (field) field.value = state[["q", "category", "tag"][index]]; });
      const visible = new Set(result.items);
      items.forEach((item) => { item.node.hidden = !visible.has(item); });
      status.textContent = root.dataset.summary.replace(/\{(from|to|total)\}/g, (_, key) => result[key]);
      empty.hidden = result.total !== 0;
      const emptyText = empty.querySelector("[data-collection-empty-text]");
      if (emptyText) emptyText.textContent = items.length ? root.dataset.noResults : root.dataset.noContent;
      const reset = empty.querySelector("[data-collection-reset]");
      if (reset) reset.hidden = items.length === 0;
      pager.replaceChildren();
      for (let page = 1; page <= result.pages; page += 1) {
        const link = document.createElement("a");
        link.href = api.write(url, id, { ...state, page }).href;
        link.textContent = String(page);
        link.setAttribute("aria-label", root.dataset.pageLabel.replace("{page}", page));
        if (page === result.page) link.setAttribute("aria-current", "page");
        link.addEventListener("click", (event) => {
          if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
              event.shiftKey || event.altKey) return;
          event.preventDefault();
          render({ ...state, page }, "push", true);
        });
        pager.append(link);
      }
      pager.hidden = result.pages < 2;
      if (focus) heading.focus();
    }
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const [q, category, tag] = fields.map((field) => field ? field.value : "");
      render({ q, category, tag, page: 1 }, "push", true);
    });
    root.querySelectorAll("[data-collection-reset]").forEach((button) => {
      button.addEventListener("click", () => render({ q: "", category: "", tag: "", page: 1 }, "push", true));
    });
    window.addEventListener("popstate", () => render(api.read(new URL(location.href), id), "replace"));
    render(api.read(new URL(location.href), id));
    form.hidden = false;
    status.hidden = false;
    root.dataset.collectionEnhanced = "true";
  }
  function start() { document.querySelectorAll("[data-wh-collection]").forEach(enhance); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();
})();
