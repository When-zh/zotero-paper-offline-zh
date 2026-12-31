# 百炼翻译服务部署说明

4.1.0 的云端体验服务已开放。正文默认在本机处理。每个 IP 在滚动 60 秒内最多 30 次，每模型每日 30,000、累计 150,000 输入字符。截止时间为 2027-01-07T16:00:00Z。正式部署使用独立配置，仓库示例默认关闭。不得重置 BUDGET_SCOPE 绕过累计额度。

公共服务入口为 `public.mjs`，请使用本目录的 wrangler.toml。此入口通过 Durable Object 按模型统一预扣输入量，记录日期、计数与限流时间戳。每日按 UTC 重置，累计值跨天保留。失败请求不返还预扣量。每次部署前先执行 `node service/test-budget.mjs` 和 `node service/test.mjs`，再用 Wrangler 做 dry-run。

在运营配置中设置每款模型的每日上限 DAILY_CHARS_PER_MODEL、累计上限 TOTAL_CHARS_PER_MODEL 和截止时间 BUDGET_END_UTC（带 Z 的 ISO 时间）。默认配置关闭服务。输入量按 JavaScript 字符串长度计算，不能等同于百炼计费 token。额度阈值需依据平台实际余量和输出长度设定。预算对象不可用时停止转发。请勿直接将绕过累计预算检查的内部模块 worker.mjs 作为公共入口。

1. 在阿里云百炼北京地域确认拟用模型「用完即停」。免费额度按模型共享，过期后请复核设置。不要开启按量付费。服务端的确认变量只用于人工确认后的放行，无法代替平台侧保护。
2. 选择托管环境。本目录提供 Cloudflare Worker 适配器，使用原生限流绑定。部署前确认网络连通性、服务商费用、隐私与数据处理条件，尤其是跨地域转发。也可在自有服务实现相同的 POST /translate 协议。
3. 仅在托管平台的服务端秘密变量中设置 DASHSCOPE_API_KEY 和 BAILIAN_WORKSPACE，后者为北京业务空间 ID。禁止写入源码、聊天、日志、浏览器脚本或安装包。将 FREE_TIER_CONFIRMED 与 PLUS_CONFIRMED 分别按 Flash 和 Plus 的实际保护状态设置为 yes。Lite 可选，默认关闭。两项均可用后再向用户开放加速与精校。
4. 运行 node service/test.mjs 验证模拟接口。实测使用自拟样本，核对两种翻译方向、英文数字、超时和 403、429 回退，并记录耗时和用量。请求只含 text、reverse 和可选 review。精校仅对未通过本地检查的片段重译。运营端仍需验证限流在真实流量下的效果，每 IP 限流不等于账户总量保护。
5. 仅在服务验证通过后，使用 python build_release.py 基础包路径 新输出目录 https://服务域名/translate 构建单独测试包。先更新隐私说明，再重测安装、正文授权、失败回退。公开发布后的版本不可复用相同版本号覆盖包。生成新版本和校验值后再更新升级清单。

### 可选用量统计

运营方可配置 STATS_SHA256 和 STATS_FROM 开启只读聚合统计。仅保留模型调用次数、成功数、用量回报覆盖数和 Token 汇总，不记录文献内容。缺少回报时不估算 Token。请勿将统计访问凭据写入仓库或客户端。运行 node service/test-metrics.mjs 验证权限和汇总逻辑。
