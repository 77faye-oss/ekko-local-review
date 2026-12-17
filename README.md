# 本地复核插件 qwen-auto-review 4.0.0 — 移植说明

给另一台 Windows 电脑安装用的导出包。包含两部分：

| 目录 | 作用 |
|---|---|
| `ekko-local-review/` | 共享实现（真身），Hermes 插件 + Ekko Studio 插件 + qwen-verified 技能都调它 |
| `qwen-verified/` | Hermes 技能（陆吾手动"本地复核"入口） |

## 一、安装位置（按本机布局改）

1. **共享实现**：解压 `ekko-local-review/` 到任意目录，例如 `D:\ekko-local-review\`。
   下面的安装脚本会按这个目录改写代码里的硬编码路径。
2. **Hermes 插件垫片**：把 `ekko-local-review\__init__.py` + `plugin.yaml` 复制到每个 profile 的
   `plugins\qwen-auto-review\` 下（default、luwu、yingzhao 各一份）。
   垫片里的 `ROOT=Path(r'...')` 必须指向共享实现目录。
   ⚠️ 更省事的做法：直接跑本包的 `install.py`，它会自动完成垫片生成 + config 注册 + 热加载。
3. **Ekko Studio 插件中心**：插件中心 → 开发插件 → 注册目录指向 `ekko-local-review\studio\`。
4. **qwen-verified 技能**：解压到 `<profile>\skills\qwen-verified\`，同样改 `scripts\ask.py`
   里的 `folder=Path('F:/HermesData/scripts/ekko-local-review')`。

## 二、需要改的硬编码（install.py 会代劳）

| 文件 | 原值 | 含义 |
|---|---|---|
| `__init__.py`、`studio/server.mjs` | `F:\HermesData\scripts\ekko-local-review` | 共享实现根目录 |
| `profile_path.py` | `F:/HermesData/.hermes`、`F:/HermesData/.hermes-web-ui/desktop-runtime` | Hermes 家目录、Ekko runtime |
| `provision.py` | `F:/HermesData/backups/ekko-local-review` | 升级备份目录 |
| `bridge.py` | `D:\HermesData\Obsidian Vault`、`F:/HermesData/.hermes-web-ui/providers/users` | 笔记库、Ekko 用户凭据 |
| `semantic.py` | `C:\...\Python311\python.exe` | 向量 worker 的 Python（需 numpy/onnxruntime/tokenizers） |
| `studio/server.mjs` | `F:/HermesData/scripts/...`、`F:/HermesData/.hermes-web-ui/desktop-runtime` | 同上 |

## 三、运行时依赖

- **Hermes runtime**：Ekko Studio 自带（`desktop-runtime\hermes\<版本>\python`），插件通过
  `active-version.json` 找它，无需单独装。
- **Python 3.11**（semantic.py 的向量 worker）：需 `numpy`、`onnxruntime`、`tokenizers`。
  没有的话语义检索自动退回纯词检索，功能不坏，只是召回弱一点。
- **本地模型**：复核默认调 `http://127.0.0.1:8083`（Basalt）和 `127.0.0.1:8748`（Ekko 代理）。
  另一台电脑若没有这两个服务，`bridge.py` 的 `local_ekko()` 会失败并退回 `RAW/v1` 直连；
  两个端口都没有时 ask.py 会报"本地复核未完成"。
- **笔记库**：vault 检索读 Obsidian 目录，路径不对就检索不到（其他功能不受影响）。

## 四、安装脚本

```
python install.py --shared D:\ekko-local-review --hermes F:\HermesData\.hermes --webui F:\HermesData\.hermes-web-ui --vault D:\HermesData\Obsidian Vault
```

它会：改写上述硬编码路径 → 生成各 profile 的插件垫片 → 在 config.yaml 注册 `qwen-auto-review`
→ 网关空闲时热加载四个钩子 → 打印回执。

## 五、验证

```
python D:\ekko-local-review\ask.py --json --mode auto --input 问题.txt
```
返回 JSON 里 `route` 为 `checked`/`vault`/`review`/`single` 即正常。

## 仓库结构

```
├── ekko-local-review 本体（review.py / bridge.py / provision.py / enroll.py 等）
│   ├── studio/          Ekko Studio 插件中心入口（plugin.json + server.mjs）
│   └── vectors/         BGE-small-zh 向量索引 + ONNX 模型（语义检索用）
├── skill/qwen-verified/ Hermes 手动复核技能（ask/bridge/checks/enhance/knowledge）
├── install.py           一键安装脚本（改路径 + 生成垫片 + 注册 + 热加载）
└── plugin.yaml          Hermes 插件清单（qwen-auto-review 4.0.0）
```

> skill/qwen-verified/scripts/ 里的 5 个 py 是旧副本垫片；正式运行时以本体目录为准
> （技能 ask.py 通过 runpy 调本体）。保留是为了让技能目录独立可用。
