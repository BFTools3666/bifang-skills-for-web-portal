/* 周期切换只选择已提供价格，不推算折扣；无 JS 时各周期文字仍可读。 */
(() => {
  "use strict";
  function enhance(root) {
    const form = root.querySelector("[data-pricing-periods]");
    const status = root.querySelector("[data-pricing-status]");
    const plans = [...root.querySelectorAll("[data-pricing-plan]")];
    if (!form || !status || !plans.length) return;
    const radios = [...form.querySelectorAll('input[type="radio"]')];
    const keys = radios.map(r => r.value);
    if (keys.length < 2 || new Set(keys).size !== keys.length) return;
    if (plans.some(plan => {
      const values = [...plan.querySelectorAll("[data-plan-price]")].map(x => x.dataset.planPrice);
      return values.length !== keys.length || keys.some(k => !values.includes(k));
    })) return; // 数据不全时保持全部周期可见，不显示失效开关。
    function render() {
      const chosen = radios.find(r => r.checked) || radios[0];
      chosen.checked = true;
      plans.forEach(plan => plan.querySelectorAll("[data-plan-price]").forEach(price => {
        price.hidden = price.dataset.planPrice !== chosen.value;
      }));
      status.textContent = (root.dataset.periodStatus || "{label}").replace("{label}", chosen.dataset.label);
    }
    radios.forEach(r => r.addEventListener("change", render));
    render();
    form.hidden = false;
    status.hidden = false;
  }
  function start() { document.querySelectorAll("[data-wh-pricing]").forEach(enhance); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, {once:true});
  else start();
})();
