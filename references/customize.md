# 自定义指南 · 换主题 / 换生图工具 / 换渠道 / 改尺寸

本 skill 的内核（流水线 + 质检）与外部工具解耦，靠 `config/profile.json` 配置驱动。
本文说明每个配置项的含义，以及想改东西时改哪里。

---

## 1. 配置文件 `config/profile.json`

由 `python scripts/setup_wizard.py` 生成（不入库）。字段：

| 字段 | 含义 | 默认 |
|---|---|---|
| `preset` | 预设名，仅作标识 | `zodiac_wallpaper` |
| `deliverable.kind` | 交付物类型（自由字符串） | `wallpaper` |
| `deliverable.count` | 张数 | `12` |
| `deliverable.width` / `height` | 单张精确像素（**质检以此为准**） | `1440` / `3200` |
| `deliverable.items` | 条目名列表（= 张数；用于命名与对照表） | 十二星座 |
| `deliverable.file_prefix` | 命名前缀 `<prefix>_01_<条目>.png` | `zodiac` |
| `storage.assets_root` | 产物根目录（批次文件夹都在它下面） | `~/Pictures/WallpaperAssets/zodiac_wallpaper` |
| `image_provider.id` | 生图方式：`chatgpt_web` 或 `manual` | `chatgpt_web` |
| `image_provider.cdp_url` | 浏览器调试端口 | `http://127.0.0.1:9222` |
| `image_provider.chrome_path` / `profile_dir` / `download_dir` | 留空则自动探测 | 空 |
| `publisher.id` | 发布渠道：`wechat_mp` 或 `export_only` | `wechat_mp` |
| `prompt.theme_file` | 主题提示词文件（相对 skill 根或绝对路径），留空 = 内置默认 | 空 |

查看当前生效配置：`python scripts/wp_config.py`
临时换配置：设置环境变量 `WP_WALLPAPER_PROFILE=<你的profile.json>`（优先级高于 `config/profile.json`）。

---

## 2. 换主题（主题提示词）

主题文件 = 一段纯文本 Markdown，**会被原样注入主 Prompt 的「分二批生成」之前**，用来覆盖「每张画什么」。
仓库自带示例：`references/themes/`（星星人云朵羊 / 波普苹果公主 / 疗愈草浪）。

写一份自己的主题文件（建议结构）：

```markdown
本批主题是「<一句话主题>」：……

统一画风（十二张必须严格一致）：
<画风、配色、材质、人物设定、构图约束>

🔴 <禁区>：不要出现文字/字母/Logo/水印……

十二张的姿态、道具、景别、机位必须各不相同，一张一个独立场景：
01 <条目1>：<姿态/道具/场景>；<景别>；<主色>
02 <条目2>：……
...
12 <条目12>：……
```

使用方式（二选一）：
- 引导里选 `[c]` 或直接改 `config/profile.json` 的 `prompt.theme_file`：`references/themes/你的主题.md`
- 命令行临时指定：`python auto_gen.py --theme references/themes/你的主题.md`

⚠️ 主题条目越多，模型越容易画串/乱序，**出图后必须逐张肉眼核对再命名**（见 SKILL.md Step 5b）。

---

## 3. 换生图工具

### 3.1 手动导入（支持任何工具：豆包 / 即梦 / Midjourney / SD / 自己画的）

把 `image_provider.id` 设为 `manual`（引导里选 [2]），流程：

1. 建批次目录：`<assets_root>\<日期>_<风格>\`，放入 `reference_image.jpg`，建 `壁纸\`、`封面\`
2. 在任意工具里按你的主题出 12 张图，**按条目顺序**放进 `壁纸\`
3. 运行：
   ```bash
   cd scripts
   python manual_ingest.py            # 自动找最新批次；也可 --batch "<批次目录>" 或 --from "<外部成图目录>"
   ```
   - 先跑 `vspec.check` 质检（尺寸 / 比例 / 铺满 / 无截图界面 / 顶部留白）
   - 全过后复制命名为 `<prefix>_01_<条目>.png` 并写 `00_命名对照表.md`
4. 尺寸不对可先放大：`python fix_wallpapers.py <批次目录>`（按 `deliverable.width/height` 等比放大，自动备份）

### 3.2 接入新的自动 provider（开发向）

自动路径目前只内置了 ChatGPT 网页版（CDP 9222）。要接别的网页工具/API，新增一个脚本实现约定即可，
参考 `auto_gen.py` 的现有实现（它就是 chatgpt_web 的参考实现）：

```
check_login() -> bool           # 判断登录态
open_session(ref_image)         # 新开干净会话
send_prompt(prompt)             # 发送提示词
wait_images(n, timeout)         # 等 n 张图并拿到本地文件
download(paths)                 # 导出入库
```
约定：
- 用 CDP / 官方 API，**不要 DOM 注入伪造事件**；
- 产物落 `assets_root\<日期>_<风格>\壁纸\`，命名 `<prefix>_01_<条目>.png`；
- 尺寸以 `wp_config.dims()` 为准；交付前必须过 `vspec`。

---

## 4. 改尺寸 / 张数 / 条目

改 `config/profile.json` 的 `deliverable`（或引导里选 [3] 自定义）：

- `width` / `height`：`vspec.py`、`fix_wallpapers.py` 都从这里读，**不用改代码**。
- `items` / `count` / `file_prefix`：命名与对照表按它来。
- ⚠️ 自动路径 `auto_gen.py` 的批量流程按 **12 张（6+6）** 校准过，其它张数请走手动导入 `manual_ingest.py`。
- ⚠️ 换比例（如日历 9:16）时，prompt 里的"竖版 9:20 / 1440×3200"字样需同步改（`auto_gen.py` 的
  `MAIN_PROMPT` 或主题文件），否则校验会按新尺寸判 FAIL。

---

## 5. 换发布渠道

`publisher.id`：

- `wechat_mp`：微信公众号草稿（需要先在浏览器登录 mp.weixin.qq.com；流程见 SKILL.md Step 6~7）
- `export_only`：只导出本地，不碰公众号

其它渠道（小红书 / 网盘等）目前没有自动化脚本；`upload_to_pan.py`（百度网盘）为本机历史脚本，按需参考。

---

## 6. 常见问题

| 现象 | 处理 |
|---|---|
| `ModuleNotFoundError: PIL / numpy` | `pip install pillow numpy` |
| `playwright` 缺失（只用自动路径才需要） | `pip install playwright && playwright install chromium` |
| 向导提示 CDP 未连上 | `python ensure_browser.py` 冷启动浏览器（自动探测本机 Chrome/Edge）；然后登录 chatgpt.com |
| 公众号提示未登录 | 在同一浏览器打开 mp.weixin.qq.com 登录后重跑 |
| 图片尺寸不对（如 841×1870） | `python fix_wallpapers.py <批次目录>` 放大回目标尺寸，再 `python vspec.py <批次目录>` |
| 想恢复默认配置 | `python setup_wizard.py --yes --force` |
