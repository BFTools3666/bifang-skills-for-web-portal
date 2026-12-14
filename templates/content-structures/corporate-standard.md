# 企业官网基础模板

适用类型：corporate。内容责任由 [页面蓝图](../../docs/PAGE_BLUEPRINTS.md) 与 [区块目录](../../contracts/page-blueprints.json) 定义；这里是类型入口，不是固定视觉主题。

1. 先按标准问答展示完整栏目范围（已明确单页则区块与辅助页），按 PAGE_CATALOG 推荐，用栏目名称给回答示例，收到选择后再定稿。
2. 读取首页：python -B scripts/site_quality.py --type corporate --family home。其他采用栏目逐项读取对应 family，同时应用 focus；不能拿通用栏目表忽略该类型。
3. required 在两档固定保留；complete 按档增加；conditional 记录适用与理由。可调整顺序并说明阅读收益，不能以缺资料或视觉极简删掉必备内容。
4. 在 structure.md 实例化所有采用栏目与区块、路由/语言和可发现入口，按 CONTENT_RULES / DEMO_CONTENT 填满内容、媒体与交互界面，内部记录模拟资料。
5. 阶段 5 收集品牌色与至少四个已选关键词，让视觉按品牌变化；首个代表页面打磨后再扩展。全部已选页面逐区块验收，正式内容替换另行检查。

精简/完善定义组件能力，不降低成品感；具体网站的正文、色彩或业务事实不得反写入此中性入口。
