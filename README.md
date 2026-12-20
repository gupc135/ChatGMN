# 合议位 ChatGMN · Windows 多 Agent 聊天室与双模型圆桌

> **项目来源与致谢**：由于 [Crosstalk](https://github.com/BladLust/crosstalk) 目前仅支持 macOS，**合议位 ChatGMN** 是在此背景下参照 [Crosstalk](https://github.com/BladLust/crosstalk) 的多房间聊天室、@ 点名接力与历史记录设计，面向 Windows 平台独立重写并优化而成的（新增原生 WebView2 桌面端、多尺寸高清图标、模型与推理强度切换、结构化圆桌共识、定向质疑议题板与桌面原会话绑定等）。
>
> **多 Agent 扩展**：ChatGMN 支持多 Agent 扩展，当前架构包含 **GPT**（Codex CLI，已接入）、**Gemini**（Antigravity CLI，已接入），以及 **Claude**、**DeepSeek（DSH）**（已预留扩展位，由 `Reserved` 占位），可通过 [chatroom/providers.py](chatroom/providers.py) 的 `Provider` 接口根据需要自行接入或添加更多 Agent（接入步骤见 [模型与扩展说明](chatroom/README.md#模型与扩展)）。

Windows 图形界面可直接从 Release 下载 `ChatGMN-v1.0.0-windows-x64.zip` 解压后双击 `ChatGMN.exe`（原生 WebView2 窗口，内嵌多尺寸高清图标，可直接固定到任务栏或发送到桌面快捷方式）。从源码克隆时，请先在项目根目录运行 `python -X utf8 -B chatroom/windows/build_launcher.py` 构建原生启动器 `ChatGMN.exe` 和桌面桥接组件 `chatroom/windows/AntigravityBridge.exe`（需 Windows x64 与 .NET Framework 4.x，WebView2 SDK 自动拉取缓存）。原 [启动聊天室.cmd](启动聊天室.cmd) 已保留并优先调用 `ChatGMN.exe`。[合议位 ChatGMN 使用说明](chatroom/README.md) 介绍多房间、模型切换、点名接力、圆桌报告、插话、停止和 Markdown 导出。下面是原有命令行与 Skill 的用法。

## 在 Antigravity 或 Codex 中直接使用

同一份 `ai-roundtable` 已安装到 `~/.agents/skills/ai-roundtable/SKILL.md`。显式调用分别使用 Antigravity CLI 的 `/ai-roundtable` 和 Codex CLI 的 `$ai-roundtable`。新会话也可直接说以下话。

> 请让 Gemini 和 GPT 讨论这个选型，最多三轮，有共识就停，最后给我共识报告和双方原文。

> 请让另一位 AI 和你完整讨论三轮，明确保留不同意见。

若旧会话没有列出技能，可新开会话加载。运行器位于 `<项目路径>\roundtable.py`。本项目的 [Skill 源文件](skills/ai-roundtable/SKILL.md) 是发布副本，安装到 `~/.agents/skills/ai-roundtable/SKILL.md` 时请将 `<项目路径>` 替换为你的实际目录；两个客户端都用用户目录的那份，更新说明后需同步。技能位置参考 [OpenAI 官方说明](https://developers.openai.com/codex/skills/) 与 [Google 官方说明](https://antigravity.google/docs/skills/)。

## 共识报告与提前结束

每轮结束时，本地程序检查双方的结构化回复。最早第二轮结束，每人必须逐字引用对方上一轮至少四个字符，明确投票接受上一轮同一份提案，原样保留提案内容，并且都没有未决问题。格式错误、改动条件、不同投票或单方有疑问时继续讨论。达到上限后依然可以保留分歧。核对的是双方的表态和引用，不能代替独立的事实验证。语义相同但措辞变化时可能多跑一轮。

目录中的 `consensus.md` 由本地程序自动整理，不增加模型调用。包含最终结论、依据、保留意见、后续行动和讨论原文链接。`discussion.md` 用于逐轮阅读，`record.json` 的 raw 字段保留模型原始回复。没收到完整一轮时保留断点，不生成最终报告。旧版自由文本记录可继续核验，无法据此判定全体同意。

本机实测包括两轮即结束的验收题和三轮保留分歧的选型题（本地 `runs/` 运行记录未随开源仓库提交）。两组实际运行了调度器。两个客户端另用只生成命令的方式验证了 Skill 选择与参数，没有嵌套派单。

## 在终端使用

在 Windows PowerShell 中运行。需要 Python 3.11+、已登录的 Antigravity CLI 和通过 ChatGPT 登录的 Codex CLI。仅使用 Python 标准库。

```powershell
Set-Location <项目路径>
python -B .\roundtable.py --topic "同样的训练预算下，怎样比较两个检测器的稳定性？"
```

## 选轮数和材料

| 选项 | 行为 |
| --- | --- |
| `--rounds 1` | 双方独立判断，共 2 次调用 |
| `--rounds 2` | 加一轮交叉审查，共 4 次调用 |
| `--rounds 3` | 默认最多 3 轮，共 4 或 6 次调用 |
| `--rounds 4` 或 `5` | 提高上限，每增加一轮多 2 次调用 |
| `--full-rounds` | 强制完成设定的全部轮次，即使已经达成共识 |
| `--demo` | 运行虚构的感知延迟题 |
| `--topic-file .\question.md` | 把指定的 UTF-8 Markdown 或 TXT 全文作为题面。最多 50 KB 且不超过 12000 字符 |
| `--gemini-model` | 默认 Gemini Neon High（`gemini-4-neon-high`） |
| `--gpt-model` | 默认 GPT-6.3 Astra（`gpt-6.3-astra`） |
| `--gpt-effort` | 新讨论默认 `high`。续跑沿用原有强度，旧版记录为 `low` |
| `--transport default` | 恢复 Codex 默认连接，用于排查问题。本机可能再次出现约两分钟的等待 |

```powershell
python -B .\roundtable.py --topic "先比较这两个候选方案的假设" --rounds 1
python -B .\roundtable.py --demo --rounds 3 --full-rounds
```

四个入口 `--topic`、`--topic-file`、`--demo` 和 `--resume` 每次只能选一个。题面和双方的讨论内容会发给两家服务，并保存在本地运行目录。文件不会递归展开链接或附件。使用前确认自己愿意把全文发给两个模型，不要包含隐私、凭据和保密材料。

## 同轮独立与恢复

同轮并行作答，双方都完成后才交换意见。Gemini 使用同一个 stream-json 进程，后续只追加 GPT 上一轮的发言和本轮任务。GPT 每轮用临时会话读取已完成轮次。调度器不连接正在使用的桌面聊天窗口。

程序打印本次运行目录，每条有效回复都会更新 `discussion.md` 和 `record.json`。前者方便阅读，后者记录原文、指定模型、耗时与用量。Gemini 的 `warm=true` 表示接着同一会话，此时原始 usage 是会话累计值。请使用核验脚本汇总，避免重复计数。

```powershell
$run = (Get-ChildItem .\runs -Directory | Sort-Object Name -Descending | Select-Object -First 1).FullName
python -B .\roundtable.py --resume $run
python -B .\verify.py $run
python -B -m unittest -v
```

只续跑自己创建的目录，保留原轮数和模型。若某一方失败，会保留另一方的成功回答。恢复后 Gemini 用已完成轮次重建上下文。已完成的记录不会再次调用模型。超时但未保存的请求可能已消耗额度。不要同时续跑同一目录。核验与单元测试不调用模型，逐字引用命中只能表明文本匹配。

## 连接和权限

调度器从子进程中移除常见 API Key 环境变量，检查 ChatGPT 登录。GPT 子进程默认通过临时 provider 指定 HTTP 流式响应，需要 OpenAI 登录，没有设置其他服务地址。保留只读沙箱，关闭讨论不需要的插件、Shell 和浏览等功能。Gemini 使用本机登录和按次生效的拒绝规则。两边仍会加载各产品自己的系统上下文。没有自动切换到付费 API 的逻辑。CLI 更新后可用 `--transport default` 对照。各账号实际扣额以服务端为准。

见 [本机计时与用量对照](BENCHMARK.md)。官方文档见 [Antigravity 连续会话](https://antigravity.google/docs/cli/headless/)、[Antigravity 权限](https://antigravity.google/docs/permissions/) 和 [Codex 非交互模式](https://developers.openai.com/codex/noninteractive/)。
