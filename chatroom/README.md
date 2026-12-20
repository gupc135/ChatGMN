# 合议位 ChatGMN · Windows 多 Agent 聊天室

优先双击上一级目录的 `ChatGMN.exe` 打开原生 WebView2 独立窗口（内嵌 16×16 至 256×256 多尺寸高清图标，可直接固定到任务栏或创建桌面快捷方式）。原 [启动聊天室.cmd](../启动聊天室.cmd) 已保留并优先启动 `ChatGMN.exe`；如需切回原 Edge 应用窗口，可运行 `python -B -X utf8 -m chatroom --edge`。两种方式共用 `data/rooms.sqlite3`，再次双击会重新打开同一工作区。未找到 Edge 时将尝试默认浏览器。Windows 需要 Python 3.11+（确保 `pythonw.exe` / `python` 在 `PATH` 中）和已登录的 Codex、Antigravity CLI。

## 第一次讨论

1. 左侧新建房间，或直接在「综合讨论」开始。
2. 右侧选择「自由聊天」或「圆桌讨论」，设置 1 到 5 轮，默认最多 3 轮。
3. 在输入框里写问题，按 Enter 发送，Shift + Enter 换行。点击回形针可附上一份 UTF-8 的 .md 或 .txt 文件，文件最多 50 KB，合计最多 12000 字符。
4. 点击消息旁的回复图标可引用原文。右上角「导出记录」会生成 Markdown 文件，包含附件全文。窄窗口可点击右上角的侧栏按钮调整设置。

自由聊天示例

> @GPT 帮我列出这项实验最需要控制的三个变量。

> @all 请各自提出一个实验方案。GPT 在回答开头点名 @Gemini，请它检查你的假设。

圆桌讨论示例

> 我有两周时间和一块显卡。要比较相机单模态与激光雷达融合测距，最小可行实验怎么设计？请明确数据划分、误差指标和失败条件。

## 点名、插话和上下文

- 开头连续写的 @GPT、@Gemini 或 @all 优先于输入框下方的收件人。正文里的例子和附件不改变收件人。自由聊天中，只有回复开头的点名会触发接力。被点名的下一位必须在用户本次邀请范围内。选择 1 轮可禁用自动接力。
- 圆桌仅限 GPT 和 Gemini 一起参加。首轮各自独立回答，同轮结束后交换意见，从第二轮起核对引用、上一轮提案和表态。双方明确接受同一份提案且无保留意见时可提前结束，达到上限仍有分歧会如实保留。报告由本机整理，无法保证观点正确。
- 每个房间同时处理一题，可排队一条插话。插话会等当前轮收齐回复，替代剩余轮次，以新问题重新计轮。点停止会结束当前调用并取消等待中的插话，已保存的文字保留。已提交请求仍可能消耗额度。失败后可引用原问题重新提问。
- 单独点名只控制这次调用谁。后续发言可携带当前房间最近最多 24 条、合计不超过 18000 字符的历史，以及单独引用的原文与本题历轮回答。需要分隔材料时另建房间。没有自动读取其他房间、原圆桌 runs 目录或桌面旧会话。
- 房间和消息保存在本地 [data/rooms.sqlite3](data/rooms.sqlite3)，未加密。讨论模式、未发送草稿和点名选择仅在当前窗口内保留。关闭窗口后当前讨论会继续，服务空闲且约 3 分钟没有客户端请求时自动退出。异常退出后再次启动会标记未完成任务，不自动补发。
- 服务只监听 127.0.0.1 的随机端口，检查 Host、Origin 和本次启动生成的访问令牌。不要转发启动地址。输入内容通过 CLI 发给所选模型，请勿输入不适合共享的信息。聊天按只读文本任务运行，不授予项目修改权限。

## 模型与扩展

当前默认沿用 [roundtable.py](../roundtable.py) 中的 GPT-6.3 Astra High 和 Gemini 4 Neon High。可在右侧「房间成员」下方直接切换 GPT（模型与推理强度）和 Gemini 模型，设置自动持久化到本地数据库 `data/rooms.sqlite3`；绑定桌面原会话时沿用原窗口模型，运行讨论期间暂禁切换。GPT 使用 Codex 的 ChatGPT 登录，Gemini 使用 Antigravity 登录。程序检查 GPT 登录方式，去掉常见 API Key 环境变量。成员旁绿点表示找到 CLI，账号状态和剩余额度以实际请求为准。

本项目是在 [Crosstalk](https://github.com/BladLust/crosstalk) 仅支持 macOS 的情况下，参照其房间、点名和历史记录设计，在 Windows 上独立重写并优化而成的。默认使用独立 CLI。选择「绑定桌面会话」后，提问和近期房间记录会进入选中的原会话，模型可能引用该会话的历史内容。停止等待不能撤回已提交的消息。

Antigravity 可在后台待命，发送时会短暂切到原窗口，提交后尝试恢复先前的窗口。请保持目标会话打开、输入框留空，写入时不要打字或切换窗口。程序会逐段核对文本，遇到草稿、内容变化或超时会停止，不会自动清空输入框或重发。若输入中断，请先核对原窗口中的草稿及发送记录。

[providers.py](providers.py) 的 `Provider` 接口定义了 `label`、`model`、`status` 及 `ask(prompt, cancel)` 方法。ChatGMN 支持多 Agent 扩展：当前已接入 **GPT**（Codex CLI）和 **Gemini**（Antigravity CLI），**Claude** 和 **DeepSeek（DSH）** 由 `Reserved` 占位作为预留扩展位；也可以根据需要自行添加更多 Agent。实际接入时按以下步骤操作。

1. 在 providers.py 实现适配器，检测依赖后将 status 设为 ready 或 missing。ask 返回非空文本，失败抛出不含隐私和凭据的 RuntimeError。
2. 使用 cancel.track(process) 注册本次创建的进程，或在 SDK 中响应 cancel.event。限制超时，落实只读权限，不把不可信消息拼进 Shell 命令。
3. 在 registry() 中替换对应的 Reserved，界面和自由聊天会读取这个注册表。既有共识逻辑固定为两位成员，新增模型后要单独扩展 consensus.py 和 engine.py 的投票规则，才能参与结构化圆桌。

## 开发与验证

Windows 启动器按窗口 DPI 从 [heyi.ico](web/heyi.ico) 设置大小图标。修改 [logo.svg](web/logo.svg) 后，在项目根目录运行 `node chatroom/dev/icons.cjs` 重新生成各尺寸，需先安装下方的开发依赖。修改 [windows/ChatGMN.cs](windows/ChatGMN.cs)、[windows/AntigravityBridge.cs](windows/AntigravityBridge.cs) 或 [heyi.ico](web/heyi.ico) 后，在项目根目录运行 `python -X utf8 -B chatroom/windows/build_launcher.py` 同时重新编译 `ChatGMN.exe` 和 `chatroom/windows/AntigravityBridge.exe`（自动拉取并缓存 WebView2 SDK 至 `chatroom/windows/webview2/`，含 `LICENSE.txt`、`NOTICE.txt`）。

在项目根目录中运行。前台模式由 Ctrl+C 关闭。已有窗口运行时，再次启动会打开现有实例。

```powershell
python -X utf8 -B -m chatroom --serve
python -X utf8 -B -m unittest -v
node --check chatroom/web/app.js
npm.cmd ci --prefix chatroom/dev --ignore-scripts
node chatroom/dev/test.cjs
```

日常使用无需 Node。前端随附 [Marked](web/vendor/LICENSE-marked) 和 [DOMPurify](web/vendor/LICENSE-dompurify) 的浏览器构建及许可，版本见 dev/package-lock.json。前端测试使用 Playwright Core、Edge 和内存模拟服务，不会调用真实模型或写入用户聊天库。
