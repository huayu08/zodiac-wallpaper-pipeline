# zodiac-wallpaper-pipeline

通用壁纸自动化工作流 Skill：**参考图 → 主题提示词 → 生图 → 规格质检 → 命名/对照表 →（可选）公众号草稿**。

默认预设是「12 星座壁纸 1440×3200」，但路径 / 尺寸 / 张数 / 条目 / 生图工具 / 发布渠道 / 主题全部可配置——
先跑一次引导向导，按你自己的需求配好，再跑流程即可。

## 它能帮你做什么

| 路径 | 你怎么用 | 说明 |
|---|---|---|
| **A. 自动路径**（ChatGPT 网页版） | `python auto_gen.py` 一条命令跑完 | 生图 → 校验 → 排版 → 存草稿（实测最稳，默认 12 星座 × 1440×3200） |
| **B. 手动路径**（任意生图工具） | 自己出图丢进 `壁纸/` → `python manual_ingest.py` | 豆包 / 即梦 / Midjourney / SD 出的图都能走：质检 → 规范命名 → 对照表 |

两种路径共用同一套**质检闸门**（`vspec.py`：尺寸 / 比例 / 铺满无黑边 / 无截图界面 / 顶部留白）与同一份配置。

## 适合谁

- 想做「一套 N 张」主题壁纸 / 日历壁纸的运营者（星座、月份、节日、IP 主题都行）
- 已经有自己的出图工具（甚至不是 ChatGPT），只想要后半段「质检 + 命名 + 存稿」的人
- 想把「参考图 → 统一画风 → 批量出图」这套方法固化成可复用流程的人

## 快速开始（5 步）

```bash
# 0) 放进 skills 目录（或任意目录直接用）
git clone https://github.com/huayu08/zodiac-wallpaper-pipeline.git
cd zodiac-wallpaper-pipeline/scripts

# 1) 首次引导：环境自检 + 5 项问答 → 生成 config/profile.json（也可 --yes 全默认）
python setup_wizard.py --check
python setup_wizard.py

# 2) 准备参考图：<assets_root>\<日期>_<风格>\reference_image.jpg（并建 壁纸\ 封面\ 子目录）
#    assets_root 默认 ~/Pictures/WallpaperAssets/zodiac_wallpaper（引导里可改）

# 3) 选一条路径跑：
python auto_gen.py            # A. ChatGPT 网页版自动：一条命令到草稿
# 或
python manual_ingest.py       # B. 手动导入：自己出图放 壁纸\ 后跑这个

# 4) 随时查配置
python wp_config.py
```

## 首次引导会问什么

| # | 问题 | 选项 |
|---|---|---|
| 1 | 交付物 | [1] 12 星座壁纸 1440×3200（默认） [2] 12 月日历 9:16 [3] 自定义张数/尺寸/条目 |
| 2 | 存到哪 | 默认 `~/Pictures/WallpaperAssets/<项目>`，当场试写验证 |
| 3 | 怎么生图 | [1] ChatGPT 网页版（CDP 9222） [2] 手动导入（任意工具） |
| 4 | 发到哪 | [1] 微信公众号草稿 [2] 仅导出本地 |
| 5 | 主题提示词 | [0] 内置默认 [1..N] `references/themes/` 现成主题 [c] 自定义 |

配置写入 `config/profile.json`（已在 `.gitignore`，是你自己的私有配置）。

## 目录结构

```
zodiac-wallpaper-pipeline/
├── SKILL.md              # 主文档：Step -1 引导 + 完整流程 + 核心规则 + 踩坑手册（必读）
├── README.md             # 本文件：做什么 + 快速开始
├── SETUP.md              # 环境依赖 + 首次上手
├── config/
│   ├── profile.example.json  # 配置样例（字段说明）
│   └── profile.json          # 你的配置（setup_wizard.py 生成，不入库）
├── references/
│   ├── customize.md          # 自定义指南：换主题 / 换生图工具 / 换渠道 / 改尺寸
│   ├── prompts.md            # 生图规格 / 提示词模板
│   ├── 数据诊断与标题规律.md   # 标题/数据复盘（公众号向）
│   ├── 文末互动模板.md / 本命物对照表.md / pitfalls.md
│   └── themes/               # 历代定稿主题的提示词存档（可复用 / 参考）
└── scripts/
    ├── setup_wizard.py       # 首次引导（环境自检 + 5 项问答）
    ├── wp_config.py          # 配置读取（所有核心脚本的统一入口）
    ├── auto_gen.py           # A 路径：ChatGPT 网页一条龙
    ├── manual_ingest.py      # B 路径：手动导入（任意工具出图）质检→命名→对照表
    ├── vspec.py              # 质检唯一判定源（尺寸/比例/黑边/截图/留白）
    ├── fix_wallpapers.py     # 等比放大到目标尺寸（自动备份）
    ├── ensure_browser.py     # 冷启动带调试端口的浏览器（自动探测 Chrome/Edge）
    └── …（排版/存稿/封面/标题等进阶脚本）
```

## 自定义（换主题 / 换工具 / 换尺寸 / 换渠道）

看 `references/customize.md`。最常用的两条：

- **换主题**：在 `references/themes/` 写一份 `<你的主题>.md`（纯文本，会被注入主 Prompt），引导里选它或 `--theme` 传入
- **换生图工具**：引导里选「手动导入」，用豆包/即梦/MJ 出图后 `manual_ingest.py` 收尾

## 注意事项

- 网页操作模拟真人（真实键盘/粘贴/鼠标）；**禁止底层 DOM 注入**（微信/ChatGPT 有风控）。
- 每批一个独立文件夹（参考图 + 壁纸 + 封面 + 文案），不同批次不混。
- 产物默认放 `~/Pictures/WallpaperAssets/`（路径可改 `storage.assets_root`）。
- 公众号相关步骤（排版/存稿/封面/原创）需先登录公众号后台；不发行只导出时 `publisher.id = export_only`。
