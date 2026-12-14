/* 确定性模型回归，不冒充浏览器视觉或真实网站验收。 */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const api = require("../assets/components/collection-state.js");
const items = Array.from({ length: 13 }, (_, i) => ({
  id: String(i), text: "Article " + i + " 中文 ＡＩ", category: i < 7 ? "Start" : "Next", tags: [i % 2 ? "One" : "Two"]
}));
const initial = { q: "", category: "", tag: "", page: 1 };
test("13 entries paginate 12 + 1 in stable order", () => {
  const first = api.select(items, initial);
  const second = api.select(items, { ...initial, page: 2 });
  assert.equal(first.items.length, 12); assert.equal(second.items.length, 1);
  assert.equal(second.items[0].id, "12"); assert.equal(second.from, 13);
  assert.equal(second.pages, 2);
});
test("combined filters search the whole collection, including second page", () => {
  const result = api.select(items, { ...initial, q: "12 ai 中文", category: "Next", tag: "Two" });
  assert.deepEqual(result.items.map(x => x.id), ["12"]); assert.equal(result.total, 1);
});
test("empty result is a valid first page, not a phantom page", () => {
  const result = api.select(items, { ...initial, q: "missing", page: 99 });
  assert.deepEqual([result.total, result.page, result.pages, result.from, result.to], [0, 1, 1, 0, 0]);
});
test("out of range and invalid pages are corrected", () => {
  assert.equal(api.select(items, { ...initial, page: 999 }).page, 2);
  for (const page of [-1, NaN, 1.5, Infinity, Number.MAX_SAFE_INTEGER + 1, "bad"]) {
    assert.equal(api.select(items, { ...initial, page }).page, 1);
  }
  assert.throws(() => api.select(items, initial, 0));
});
test("one item does not create a second page", () => {
  assert.equal(api.select(items.slice(0, 1), initial).pages, 1);
  assert.equal(api.select([], initial).total, 0);
});
test("URL state preserves unrelated params, base path and fragment", () => {
  const origin = new URL("https://example.invalid/sub/en/blog/?campaign=a&other-page=2#articles");
  const state = { q: 'a & 中文 "<"', category: "Start", tag: "One", page: 2 };
  const result = api.write(origin, "blog", state);
  assert.equal(result.searchParams.get("campaign"), "a");
  assert.equal(result.searchParams.get("other-page"), "2");
  assert.equal(result.pathname, "/sub/en/blog/"); assert.equal(result.hash, "#articles");
  assert.deepEqual(api.read(result, "blog"), state);
  assert.equal(origin.searchParams.has("blog-page"), false);
});
test("reset removes owned params only and canonical write is idempotent", () => {
  const u = new URL("https://example.invalid/?blog-page=9&blog-q=test&keep=yes");
  const cleared = api.write(u, "blog", initial);
  assert.equal(cleared.search, "?keep=yes");
  assert.equal(api.write(cleared, "blog", initial).href, cleared.href);
});
test("invalid collection names rejected and arbitrary search is literal", () => {
  assert.throws(() => api.read(new URL("https://example.invalid/"), "../bad"));
  assert.equal(api.select(items, { ...initial, q: "[a-z]+ <script>" }).total, 0);
});

// 执行实际增强脚本，复现精简版缺少两个select后整组搜索/分页失效的风险。
const vm = require("node:vm");
const fs = require("node:fs");
test("search-only DOM enhances, searches page two, resets and restores history", () => {
  const make = (extra = {}) => Object.assign({
    hidden: true, value: "", textContent: "", children: [], handlers: {}, attrs: {},
    addEventListener(name, fn) { this.handlers[name] = fn; },
    setAttribute(name, value) { this.attrs[name] = value; },
    replaceChildren() { this.children = []; }, append(node) { this.children.push(node); },
    focus() { this.focused = true; }
  }, extra);
  const q = make(), status = make(), pager = make(), heading = make(), reset = make();
  const emptyText = make();
  const empty = make({ querySelector: selector => selector.includes("empty-text") ? emptyText : reset });
  const form = make({ elements: { namedItem: name => name === "q" ? q : null } });
  const cards = items.map(x => make({ hidden: false, dataset: { itemId:x.id, category:x.category, tags:JSON.stringify(x.tags) }, textContent:x.text }));
  const nodes = { form, status, empty, pages:pager, heading };
  const root = {
    dataset:{whCollection:"blog",pageSize:"12",summary:"{from}-{to}/{total}",pageLabel:"Page {page}",noResults:"No results",noContent:"Empty"},
    querySelector: selector => nodes[selector.slice(17, -1)],
    querySelectorAll: selector => selector === "[data-collection-item]" ? cards : selector === "[data-collection-reset]" ? [reset] : []
  };
  const location = { href:"https://example.invalid/blog/?keep=1&blog-category=Hidden&blog-tag=Hidden" };
  const events = {};
  const history = Object.fromEntries(["replaceState","pushState"].map(key => [key, (_a,_b,url) => { location.href=url.href; }]));
  const window = { WhCollection:api, addEventListener:(name,fn) => { events[name]=fn; } };
  const document = { readyState:"complete", querySelectorAll:() => [root], createElement:() => make() };
  vm.runInNewContext(fs.readFileSync(require.resolve("../assets/components/content-list.js"),"utf8"),{window,document,location,history,URL});
  const visible = () => cards.filter(x => !x.hidden).map(x => x.dataset.itemId);
  assert.equal(root.dataset.collectionEnhanced,"true");
  assert.equal(form.hidden,false); assert.equal(visible().length,12);
  assert.equal(new URL(location.href).search,"?keep=1");
  pager.children[1].handlers.click({button:0,preventDefault(){}});
  assert.deepEqual(visible(),["12"]); assert.equal(heading.focused,true);
  q.value="Article 12"; form.handlers.submit({preventDefault(){}});
  assert.deepEqual(visible(),["12"]); assert.equal(status.textContent,"1-1/1"); assert.equal(pager.hidden,true);
  q.value="missing"; form.handlers.submit({preventDefault(){}});
  assert.equal(empty.hidden,false); assert.equal(visible().length,0);
  reset.handlers.click(); assert.equal(visible().length,12); assert.equal(q.value,"");
  location.href="https://example.invalid/blog/?keep=1&blog-page=2"; events.popstate();
  assert.deepEqual(visible(),["12"]); assert.equal(status.textContent,"13-13/13");
});
