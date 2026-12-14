# 阶段 8：上线记录

本模板用于完整候选和首次上线；已上线站点符合 docs/MAINTENANCE.md 条件的纯栏目内容发布改用 templates/content-update.md，不用本模板要求其重做全站交接。

- 日期、负责人、授权来源与范围：
- 精确候选、源码身份、产物摘要、验收证据：
- 部署前快照 ID/计划位置、独立复验旁证路径；成功后部署关联另记，不改已摘要绑定的候选证据：
- runtime 的 productionOrigin、确认来源及与 analytics productionOrigins 的一致性：
- 目标环境、正式域名、部署工具与配置来源：
- 将产生的外部变化，是否包含生产测试线索：
- 上一个生产部署 / 首发恢复方式：
- 候选未获有效发布例外的 `must-change` 清零、逐项保留例外及来源、占位扫描与人工复读结果：
- `module-components` 与 `delivery` 候选证据：
- HTTPS、CSP、HSTS 适用范围、Referrer-Policy、Permissions-Policy 的上线配置与复核：
- HTML/指纹资源缓存、文本压缩、HTTP/主机/路径重定向矩阵：
- 预览环境认证/访问边界、noindex、数据和分析隔离：
- 实际部署操作、时间、退出结果与部署 ID：
- 正式 URL 复核项、证据和未执行项：
- 实际回滚操作或经核实的恢复路径：
- 不可被部署回滚撤销的外部状态：
- 最终状态：
- 交接记录路径、交接负责人、完成状态与未交接项：

准备阶段保存在当前候选证据目录；真实发布成功后或生产事件发生时才写入项目发布记录。上线成功后另从 `templates/handoff.md` 形成 `docs/site/handoff.md`，不得在本记录中保存帐号密码、令牌、私钥或恢复密钥。
