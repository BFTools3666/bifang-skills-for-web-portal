/* 小型静态集合的确定性查询；浏览器与 Node 回归共用模型。 */
(function (scope) {
  "use strict";
  const clean = (value) => String(value || "").normalize("NFKC").trim().toLocaleLowerCase();
  function positive(value) {
    const number = Number(value);
    return Number.isSafeInteger(number) && number > 0 ? number : 1;
  }
  function keys(id) {
    if (!/^[a-z][a-z0-9-]*$/.test(id)) throw new Error("Invalid collection ID");
    return ["q", "category", "tag", "page"].map((field) => id + "-" + field);
  }
  function read(url, id) {
    const [q, category, tag, page] = keys(id).map((key) => url.searchParams.get(key) || "");
    return { q, category, tag, page: positive(page) };
  }
  function write(url, id, state) {
    const result = new URL(url.href);
    const values = [state.q.trim(), state.category, state.tag, state.page > 1 ? String(state.page) : ""];
    keys(id).forEach((key, index) => {
      result.searchParams.delete(key);
      if (values[index]) result.searchParams.set(key, values[index]);
    });
    return result;
  }
  function select(items, state, pageSize = 12) {
    if (!Number.isSafeInteger(pageSize) || pageSize < 1) throw new Error("Invalid page size");
    const terms = clean(state.q).split(/\s+/u).filter(Boolean);
    const matches = items.filter((item) =>
      (!state.category || item.category === state.category) &&
      (!state.tag || item.tags.includes(state.tag)) &&
      terms.every((term) => clean(item.text).includes(term)));
    const pages = Math.max(1, Math.ceil(matches.length / pageSize));
    const page = Math.min(positive(state.page), pages);
    const start = (page - 1) * pageSize;
    return { items: matches.slice(start, start + pageSize), total: matches.length, pages, page,
      from: matches.length ? start + 1 : 0, to: Math.min(start + pageSize, matches.length) };
  }
  const api = { read, write, select };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else scope.WhCollection = api;
})(globalThis);
