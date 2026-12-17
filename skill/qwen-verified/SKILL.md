---
name: qwen-verified
description: 用户说“本地复核”“Qwen 复核”或问复核插件升级时用。按需只读复核+升级流程。
---

# 陆吾本地复核

仅在用户指定本技能或明确要求“本地复核”时使用。保留用户问题里的原始数字、单位、排序、时间范围和条件。将任务作为纯文本发给本机助手。请勿附认证信息、无关聊天、整份个人档案或隐藏提示。

1. 通过写文件工具在当前临时目录新建唯一的 UTF-8 文本文件，只写待复核问题。文件名使用安全的随机标识。不得覆盖原文件。不要把用户文本拼到命令行。也可使用支持标准输入的本机工具。
2. 用 PowerShell 调用下面的程序。将示例中的 input.txt 替换为本轮创建的临时文本路径。只传自己创建的输入文件。工具受限时直接说明未运行，不能伪称验证成功。
3. 用返回的 answer 作答。route 为 checked 时按 tool 区分本机状态采样、受限 Python 解释或专用程序计算。review 是同一模型自适应复核，不保证正确。vault 需在答复中标注 sources 里实际支持结论的文件与行号，历史快照要说明日期。出现 unconfirmed_tool、rejected、unverified、no_evidence 或错误时，说明限制并核对，切勿将未经验证的数字作为定论。完成后仅清理本轮创建的临时输入文件。

~~~powershell
& 'F:\HermesData\.hermes-web-ui\desktop-runtime\hermes\1.0.0\win-x64\python\venv\Scripts\python.exe' -B -X utf8 'F:\HermesData\.hermes\profiles\luwu\skills\qwen-verified\scripts\ask.py' --mode auto --json --input 'input.txt'
~~~

可选模式为 auto 自动，vault 查本机 Obsidian 主文档，deep 自适应复核，status 只读本机状态，code 受限整数 Python 复核，standard 单次，quick 快速。默认 auto。问题指向历史笔记时用 vault。只复核当前文本，不能代替执行实际任务。工具没有命令执行、外部联网、生产数据库或消息发送权限。不要重启网关或改配置。

结构化输入示例

- 预算120分，价格列表[20,54,64,88]，每种一件，恰好选2件，求最大总价。
- 订单明细(数量,单价分)为[(3,109),(7,233)]。合计按85%收取，四舍五入到整数分，再减30分。返回原价和实付。
- 单机任务(开始,结束,收益)为[(0,4,10),(1,3,8),(3,6,9)]。左闭右开，求无重叠最大收益。
- 仅核对自带行数据、不依赖真实库的单行数值 SQLite 查询。禁止将外部文件、生产库或用户生成的代码作为可执行命令。

## 插件升级与维护

本复核系统的真身是共享目录 `F:\HermesData\scripts\ekko-local-review`（review.py、provision.py、enroll.py、studio/ 等）；`.hermes\plugins` 及 luwu/yingzhao profile 下的 `qwen-auto-review` 只是薄垫片，直接 import 共享目录的 review.py。升级 = 改共享代码并升 plugin.yaml 的 version——没有远程最新版可拉，plugin.yaml 里的版本号就是现状。

1. 改 `F:\HermesData\scripts\ekko-local-review` 下的文件，升版本号。
2. 同步三套 profile（default/luwu/yingzhao）：用 desktop-runtime 的 venv python 跑 `provision.py <profile名>...`。它自动备份旧文件到 `F:\HermesData\backups\ekko-local-review\时间戳-profile\`，原子替换垫片，等网关空闲后热加载四钩子，写 receipt.json 回执。
3. 验证：查备份目录里的 receipt.json，确认 hook=true 且 pid_unchanged=true；渠道和定时任务不受影响。
4. 回滚：把备份目录整份复制回去，再跑一遍 provision。
5. 批量发现（含新建 profile）用 `enroll.py`，按 `backups\enrollment.json` 对照自动补齐。

坑：provision.py 顶部的 `legacy` 哈希表登记了垫片的合法哈希；手改过垫片文件（__init__.py / plugin.yaml）必须把新哈希加进去，否则报 "existing plugin edited"。Ekko Studio 插件中心的「本地自动复核」（studio/plugin.json）是全局入口，qwen-verified 技能与它调用同一套共享代码，改代码两边同时生效。

版本号有两层、各自独立维护，升级时必须三处同步：Hermes 侧 `plugin.yaml` 的 version、Ekko 侧 `studio/plugin.json` 的 version、`studio/package.json` 的 version。插件中心显示的是 studio 侧的版本号——只升 plugin.yaml 会出现"插件中心显示旧版本"的不同步。Ekko 对这套插件是 development 模式注册（state.json 的 developmentDirectory 直接指向共享 studio 目录），改完即生效无需重装；旧版本快照留在 records 的 previous 字段供回滚。
