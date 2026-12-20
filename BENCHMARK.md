# Windows 三轮讨论实测 · 2026-12-20

同题同模型，三轮从约 402 秒降到 36.88 秒。旧版记录是串行调用之和，新版记录是调度器运行时间，包含登录检查和进程收尾。两组均不含独立的诊断探针和额度查询。每版各测一次，不能当作长期平均值。

## 为什么 GPT 每次约两分钟

使用 Codex 0.179.0-alpha.5.1 和 gpt-6.3-astra，推理强度 low。两次探针均仅要求回答 OK。下表摘自本机单调时钟计时与 CLI 事件。

| 事件 | 默认传输（秒） | 直接 HTTP（秒） |
| --- | ---: | ---: |
| thread.started | 0.12 | 2.02 |
| turn.started | 1.70 | 2.06 |
| 重试 | 30.14、45.36、60.79、76.69、93.25 | 无 |
| falling back to HTTP，原因为 request_timeout | 111.15 | 无 |
| turn.completed | 114.58 | 6.81 |
| 进程退出 | 116.29 | 9.57 |

本机默认 WebSocket 连接尝试超时，耗尽重试后回退 HTTP。超时位置更上游的原因没有确定。未修改系统网络、代理或用户全局配置。调度器只对本次 Codex 子进程指定 requires_openai_auth=true 和 supports_websockets=false，不指定其他地址。机制参考 OpenAI 官方开源代码 [客户端回退](https://github.com/openai/codex/blob/main/codex-rs/core/src/client.rs) 和 [传输与重试配置](https://github.com/openai/codex/blob/main/codex-rs/model-provider-info/src/lib.rs)，主分支可能与本机版本不同。

## 同题三轮

题目均为虚构的感知延迟测试，使用 Gemini 4 Hydrogen Low 和 GPT-6.3 Astra Low。新版将建议篇幅从 180 字缩到 150 字，调整了提示措辞，关闭 GPT 部分工具，同轮并行，并让 Gemini 复用进程。以下比较反映整套改动的效果。

| 指标 | 原始记录 | 优化记录 |
| --- | ---: | ---: |
| GPT 三次耗时（秒） | 118.53 / 119.01 / 120.29 | 10.82 / 11.55 / 9.63 |
| Gemini 三次耗时（秒） | 14.71 / 15.11 / 14.21 | 15.04 / 7.09 / 6.12 |
| GPT input_tokens | 37,863 | 26,895 |
| GPT cached_input_tokens | 8,832 | 2,432 |
| GPT 扣除缓存后输入 | 29,031 | 24,463 |
| GPT output_tokens | 319 | 290 |
| Gemini input_tokens | 55,398 | 24,201 |
| Gemini cache_read_tokens | 0 | 33,506 |
| Gemini output_tokens | 2,395 | 2,405 |
| 后两轮引用对方原文 | 4/4 | 4/4 |

两家的缓存口径不同。Gemini 按 [Google 官方连续会话说明](https://antigravity.google/docs/cli/headless/) 对同一会话的累计计数做差分。GPT 使用每次 turn.completed 的 usage。不能将 token 降幅直接视为订阅折扣。优化前后两次真实讨论之外，本次诊断另用了两次 GPT 短请求。

本次复测前后，agy usage 返回的 Gemini 周剩余额度均为 34.0963%，五小时剩余额度均为 98.7699%。两分钟后查询仍未变化，不能据此判定零消耗。没有取得 ChatGPT 精确扣额。需要较少调用时可选一轮或两轮。
