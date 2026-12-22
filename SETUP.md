# 环境依赖与首次上手（SETUP）

接手这套流水线前，先确认下面这些前置条件。缺一个都会卡在半路。
**推荐直接运行引导：`cd scripts && python setup_wizard.py --check`，它会自动告诉你缺什么。**

## 0. 一分钟自检

```bash
cd scripts
python setup_wizard.py --check   # 看：python 库 / 浏览器 CDP / 当前配置
python setup_wizard.py           # 交互式引导，5 项问答生成 config/profile.json
```

## 1. 运行环境

- 操作系统：Windows（脚本含 Windows 路径与 Git Bash 假设）；Linux/macOS 需自行改路径
- Python：3.10+
  - 质检需要：`pip install pillow numpy`
  - 自动路径（ChatGPT 网页版）需要：`pip install playwright && playwright install chromium`
  - 手动导入路径（`manual_ingest.py`）只需要 pillow + numpy

## 2. 浏览器与登录态（仅自动路径需要）

脚本通过 CDP 连接**已运行的浏览器**（默认端口 9222，可在 config 改 `image_provider.cdp_url`），复用登录态：

- ChatGPT 网页版（chatgpt.com）已登录，Cookie 有效
- 微信公众号后台（mp.weixin.qq.com）已登录（要发公众号才需要）

浏览器由 `scripts/ensure_browser.py` 启动：**自动探测本机 Chrome / Edge / Playwright chromium**，
profile / 下载目录默认放 `~/.wallpaper-workflow-runtime/`，
可在 `config/profile.json` 的 `image_provider.chrome_path / profile_dir / download_dir` 覆盖。

登录失效时，流程会停在「请人扫码」这一步——这属于正常的人工兜底。

## 3. 磁盘路径

所有路径来自 `config/profile.json`（引导时设定）：

- 批次文件夹：`<storage.assets_root>\<日期>_<风格>\`
  - 默认 `~/Pictures/WallpaperAssets/zodiac_wallpaper/<日期>_<风格>/`
- 每批目录结构：`reference_image.jpg` + `壁纸\` + `封面\` + 文案 md + `00_命名对照表.md`

不想存 F 盘？引导第 2 步直接输你想要的目录（当场会试写验证）。

## 4. 规格（可改）

默认交付规格 = **1440×3200，竖版 9:20，12 张**。写在 `config/profile.json` 的 `deliverable`：

```json
"deliverable": {"count": 12, "width": 1440, "height": 3200,
  "items": ["白羊座","金牛座", ...], "file_prefix": "zodiac"}
```

`vspec.py` / `fix_wallpapers.py` 都从这里读尺寸。换尺寸时注意 prompt 里的规格字样也要同步（见 references/customize.md）。

## 5. 首次运行步骤

1. `python setup_wizard.py` 完成引导（会同时检查 CDP / 目录 / 库）。
2. 自动路径：`python ensure_browser.py` 启动浏览器 → 打开 chatgpt.com 确认登录 → 准备一张参考图按 `SKILL.md` Step 0~8 走一批。
   手动路径：建批次目录放好参考图 → 自己出图放进 `壁纸\` → `python manual_ingest.py`。
3. 若选了公众号渠道：先在浏览器登录 mp.weixin.qq.com。

## 6. 常见问题

- **连不上 9222**：浏览器没开，或没带 `--remote-debugging-port=9222` 启动。用 `ensure_browser.py` 冷启动。
- **`setup_wizard.py --check` 说缺库**：按提示 `pip install ...`。
- **ChatGPT 卡「正在分析图片」**：视觉链路挂死，新开会话重发（见 SKILL.md 坑⑱）。
- **公众号弹窗拦点击**：系统通知弹层，见 SKILL.md 坑记录的处理方式。
- **图片尺寸不是 1440×3200**：`python fix_wallpapers.py <批次目录>` 放大，再 `python vspec.py <批次目录>` 复检。

## 7. 安全红线

- 绝不底层注入 DOM / 伪造事件，只用真实键盘、粘贴、鼠标点击。
- 公众号后台 token 等敏感信息已脱敏（文档里为 `<TOKEN>` 占位），不会随仓库分发。
- 自己的 `config/profile.json` 已在 `.gitignore`，不要提交。
