# 12星座壁纸流水线 · 已知坑 & 修复（完整表）

> 每批执行前扫一眼，踩过的坑不重复踩。按流程阶段分组。

## A. 浏览器 / 环境

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 1 | 内置 ImageGen 样张 | 风格偏差大+水印 | 用用户自己的 ChatGPT 网页版 |
| 2 | MCP 连接器不显示 | 自定义连接器列表看不到 | 弃用 MCP，改纯本地 Python 脚本 |
| 4 | viewport=None | 元素不可见 | 脚本显式设 viewport 1280×900 |
| 6 | 双控制器抢 9222 | connect 全失败 | 独立 chromium 子进程，Python 零残留 |
| 10 | 公众号页面掉了 | Cookie 失效 | 持久化 profile；重开+人扫码 |
| 14 | **每次打开都杀程序** | 旧启动器退出即关浏览器 | `ensure_browser.py` 复用优先；红线：永不 taskkill |

## B. 生图 / 下载（ChatGPT）

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 3 | 下载抓页面缩略图 | 画质差 | 抓 estuary CDN 原图 URL，fetch blob |
| 7 | 重复图 | 12 张有相同 | MD5 去重 |
| 25 | **ChatGPT 媒体查看器弹窗挡输入框** | 看图后点不到 composer | `close_viewer_and_send.py` 先 Esc 关弹窗再发文本 |
| 29 | 消息②触发"先生成第1批" | 后续消息被挤到一起/合并 | 已废弃消息②，主Prompt发完GPT自动出第1批 |
| 30 | 消息③写"生成第2批6张："前缀 | GPT 产出 "Planned image set" 合集 | 直接给星座名：`天秤、天蝎、射手、摩羯、水瓶、双鱼,生成独立的分开的6张图` |
| 31 | 每条消息之间不刷新页面 | 多条 prompt 被合并到同一条 user message | 每条消息间刷新页面；用发送按钮不靠回车 |

## C. 存储 / 校准

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 5 | set_input_files 只传 1 张 | 公众号只显示 1 图 | 一次性传数组（12 张） |
| 8 | 宫格 vs 独立图 | 公众号要一张张点开 | 弃用宫格，回归麻雀 3 列排版 |
| 15 | **封面下载打不开** | 下载目录异常/被拦截 | 启动器加 `--download-default-directory` + `set_download_dir.py` |
| 32 | 图片存 C 盘 | C 盘易满（仅剩 ~47GB） | 一律存 `F:\WorkBuddyAssets\12星座壁纸\<日期_风格>\`，C 盘清零 |
| 33 | 一批 >12 张 | 重复/合集混入 | 每批固定 12 张；多余张移入 `_多余_*` 隔离留底 |

## D. 麻雀排版（A 版主路径，2026-08-25 恢复）；封面改由 GPT 生成（不走麻雀封面，坑26 相关行仅历史参考）

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 11 | 麻雀产出形态 | 复制导出实际是拼接图 | 粘贴后只渲染前3张，其余散入素材库（正常） |
| 18 | **麻雀按钮被遮挡** | 文本 span 被父容器盖住，普通 click 超时 | **JS click（事件冒泡）**：`el.click()` 自动命中绑定点击的父级 |
| 19 | **麻雀上传异步** | 上传后槽位 60s 不出现 | 以**配额变化**判断上传成功；等槽位≥12 再复制导出 |
| 27 | **麻雀模板卡片超出视口** | viewport=None 时坐标点击落空 | 用 Playwright locator（自动滚动）或 scrollIntoView 后再点击 |
| 28 | **麻雀残留导致超 12 张** | 上一篇没清空 + 新传 = 混入导出 → 公众号超 12 张 | 清空画布用 `❌删除` 计数验证归零；上传后验证正好 12 槽；粘贴后验证新增 24（12图×2）；**每篇保持 12 张、系列分开** |
| 26 | **封面模板选错** | 选成三图封面/左右双图/两行五图头像 | 用户指定：**「两行五图头像」（两列共10张）**，勿选别的；复制导出后回麻雀制作封面→高清生成→自动下载 |

## E. 公众号存草稿

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 9 | #title height=0 | 标题填不进去 | ❌**已废止**：v2 起一律真实聚焦 `#title` + `Ctrl+V` 粘贴（或 `keyboard.type`），**严禁** `el.value=` / `dispatchEvent`（封号红线，见核心规则#7）。参考 `upload_and_text.py` / `wechat_publish_v4.py`（已改安全写法，经 py_compile 验证） |
| 12 | 公众号封面不自动带 | 粘贴后封面空白 | 手动上传麻雀封面图（勿用默认首图糊弄） |
| 13 | 公众号正文只显示 3 张 | 粘贴后可视区仅顶部 3 张 | 正常行为，预览/发布后以手机端为准 |
| 16 | **封面有编辑中间步骤** | 上传后进裁切弹窗 | 上传→下一步→编辑封面→确认，共 4 步 |
| 17 | **原创须勾协议复选框** | 不勾无法点确定 | 填原创必须先勾"我已阅读并同意…" |
| 20 | **公众号正文是 ProseMirror** | `#ueditor_0` 是 div 不是 iframe；正文 contenteditable | 定位 `div.ProseMirror` 含"从这里开始写正文"；页面 15 img 是工具栏图标勿误判 |
| 21 | **新建图文必须 isNew=1** | 不带则打开上一次旧草稿 | URL 加 `isNew=1` |
| 22 | **作者选历史第一项** | 键盘输入无效/不一致 | 点输入框→弹历史→选第一项「关注👉」（带钥匙图标官方账号） |
| 23 | **原创被"退出登录"系统弹窗拦截** | "未授权使用切换账号能力…"关掉又弹回，原创无法声明 | 账号需勾选「允许切换登录」；**人手动兜底** |
| 24 | **草稿箱图标按钮 JS click 不生效** | 编辑/删除需真实点击 | 用真实鼠标点击图标；编辑会在新标签页打开 |
| 34 | **封面上传 filechooser 超时** | 点"上传文件"后 filechooser 反复超时，expect_file_chooser 不触发 | **已攻克（玉蕊花灵批）**：走「从图片库选择」弹窗 → 点「上传文件」后，直接对页面隐藏的 `input[type=file]`（accept 含 image/png 那个）`set_input_files()` → 图片进图片库弹窗 → 点第一个 `weui-desktop-img-picker__item` 选中 → 「下一步」→「确认」。参考 `upload_cover3.py` + `upload_cover5.py` |
| 39 | **麻雀上传后停在「未排序素材」** | 12 张已上传但 slot_count 卡在 3，80s 无变化 | 「随机排序」按钮点击后还会弹**确认弹窗**（"随机图片排序…我点错了/开始随机"），必须再点「开始随机」才执行；点完图进 `SECTION.mq_page_box` 内 12 个带 `data-maque-box-index` 的 img 才算完成 |
| 40 | **slot_count 统计 unique index 是误判** | 12 图只有 index 0/1/2 循环，unique=3 ≠ 排版失败 | 判断排版完成应数 `SECTION.mq_page_box` 内 img 总数（=12），不是 unique index 数 |
| 41 | **「随机排序」打乱星座顺序** | 复制导出的 URL 顺序 ≠ zodiac_01~12，认领文案全错位（白羊配到双鱼的图） | **必须像素比对验证**：下载剪贴板 URL 图 vs 本地 zodiac 缩略图逐对匹配（`verify_clip_hd.py`，160x160 RGB 距离，margin>5000 可信）；错位则用映射重排 URL 重拼正文（`fix_body_order.py`）。粘贴后验证 12 条认领文案位置严格递增（白羊→双鱼） |
| 42 | **草稿箱列表 UI 渲染不稳定（卡片消失假象）** | 列表卡片 3张→2张→1张 递减，草稿"消失" | 假象！用页面内 fetch 调 `/cgi-bin/appmsg?action=list_ex&type=77&token=xxx&f=json` 验证（返回 total+title+update_time），草稿其实都在 |
| 43 | **列表卡片点不开编辑页** | expect_popup 捕获到又立即 TargetClosedError | 用 API 拿 `appmsgid`，直接构造 URL：`appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=10&token=xxx&appmsgid=XXX&itemidx=1` |
| 44 | **原创声明状态判定关键字错** | 检查「已声明」始终 False | 已声明的实际表现：原创区文本显示「文字原创 · 作者: xxx」，`.js_original_apply` 类含 `js_edit_ori`；「无需声明」= 系统判定（如文字不足300字），图片型文章常见 |

## F. 标题重构（dbs 方法论）

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 35 | GPT 标题直接用 | 缺张力（无数字/反差/结果承诺） | 必须用 dbs-xhs-title 方法论重构：公式判定→张力6项检查→定稿后才进公众号 |
| 36 | 上下文太长无法重跑方法论 | 新会话忘了流程 | 调用本 skill（zodiac-wallpaper-pipeline），按 SKILL.md 流程执行 |
| 37 | **封面图被传进正文** | `input[type=file].last` 或 `set_input_files` 传封面图时误插入正文第一张 | 封面图只走「封面设置」弹窗；正文在粘贴麻雀导出后必须验证 img=24（12图×2），第一张必须是白羊座壁纸，绝不混入封面/参考图 |
| 38 | **文末缺互动文案** | 正文只有 12 张壁纸、无引导互动 | Step 7 必做：文末粘贴固定互动文案（本命星座/评论/点赞在看/关注模板，见 SKILL.md），粘贴后验证 img 仍=24 |

## G. v2 精简纠偏（本次会话新增，已固化进 SKILL.md）

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 45 | **排版工具(麻雀)额度耗尽** | mque 配额 40/40，无法上传 | **切原生模式**：跳过麻雀，直接公众号原生排版 + GPT 生成封面（`download_cover.py`）。固化核心规则#8，流程默认模式 A |
| 46 | **粘贴外源 text/html 到公众号无效** | 正文空白，剪贴板 HTML 不被接受 | 改用 `upload_and_text.py`：先上传 12 图插入正文，再用真实键盘/粘贴在每个图后插文案。固化核心规则#7 |
| 47 | **文案首字符被吞** | 光标紧邻图片时 `keyboard.type` 首字丢失（如"白羊座"变"羊座"） | 插文案前先按 `ArrowRight` 退出图片选区，再 `keyboard.type`，末尾 `Enter` 换行 |
| 48 | **重复草稿 / 调试残留** | 多次重跑使编辑器 12 图但文案空，或存出重复草稿 | 存稿前 `check_draft.py` 确认草稿箱无本批；残留用 `clear_editor.py` 清空。**已发布批次绝不重复保存** |
| 49 | **文件夹混乱 / 批次混在一起** | 批次文件夹混入下载图、截图、多余副本、脚本 | `clean_batch_dirs.py` 把杂项移入 `_清理暂存_<日期>/`（不删）；每批只留 zodiac_01~12 + reference_image + md + 一个封面 |
| 50 | **🔴 封号风险（底层 DOM 注入）** | `el.value=` + `dispatchEvent` 伪造事件被风控识别为脚本 | 标题/作者/文案一律真实聚焦 + `Ctrl+V` 或 `keyboard.type`；点击用 `locator.click()`/`page.mouse.click()`；废除 `evaluate(()=>el.click())` 与 `dispatchEvent` 鼠标事件。已改 6 个脚本经 py_compile |
| 51 | **GPT 封面报"出了点问题"** | 封面 prompt 偶发失败 | `refresh_chat.py` 刷新后重试一次，通常成功 |
| 52 | **异常批次不再补** | 历史批次缺张（如三丽鸥紫梦0张、樱花国风9张）但已发布 | 用户确认已发布则**不再重新生成/补张**，保持现状仅作存档 |
| 53 | **🔴 GPT 只出 1 张/回文本就停，流程直接跳封面** | 发完 prompt 后 GPT 偶发只生成 1 张或回一段文本就停；旧流程只靠"等待计数"，未看页面就进入标题/封面，导致批次残缺 | **生成过程强制校验**：每批次出图后、发下一条前，必须 `verify_generation.py --expect <N>` 并看截图确认 N 张独立竖图；不达标（<N 或「出了点问题/Planned image set」）立即停下补生成/刷新，绝不允许越过校验进标题或封面。wait_for_images 达标后也自动截图留底 |
| 54 | **等待只看计数不看内容** | `wait_for_images` 达标即过，但实际可能是合集/占位图/异常 | 校验脚本额外检测「最后一条 user 后」图数 + 异常文本；截图存 `chat_check_<expect>_<时间>.png` 肉眼确认 |

## H. 上传幂等（🔴 致命级：污染微信素材库）

| # | 坑 | 现象 | 修复 |
|---|---|---|---|
| 55 | **🔴 重复上传污染微信素材库（致命）** | 同一张壁纸被反复上传，素材库堆积大量重复图；正文看着正常（12张）所以长期无感 | **四层防护，已固化进 `rebuild_draft_body.py`**：<br>**① 预检幂等（清空之前）** — 脚本最先用本地 MD5 与正文已有图指纹比对，若 12 张全中则 `skip_upload=True`，**跳过清空+上传**，直接进文案阶段。顺序至关重要：先清空再查重等于没查。<br>**② 逐张幂等** — 上传前查本图 MD5 是否已在正文，命中就跳过。<br>**③ 严格确认（感知 loading）** — `wait_new_image()` 轮询「新图出现 or 仍在上传中」。判定失败需满足：无新图 **且** 无上传中指示器 **且** 持续 30s。图片在微信后台 loading 时数不到新图，**此时绝不重试**。<br>**④ 禁止盲目重试** — `set_input_files` 抛异常 ≠ 上传失败。旧代码重试 3 次 + 换 file_chooser 再传一遍 = 同一文件传多次。新逻辑：异常后先确认是否已成功，未成功才走第二条路径（仅一次），再失败即中止并截图 `_upload_fail_NN.png`。 |
| 56 | **公众号编辑器登录态被风控踢掉** | 脚本 `goto()` / `new_page()` 打开 `appmsg_edit` → 页面显示"登录超时/请重新登录" | 微信风控识别非正常入口。**必须真实鼠标点击链路**：在已登录 `home?t=home/index` 页用 `locator.click()`（派发完整 mousemove→mousedown→mouseup）进入编辑器。<br>⚠️ `page.evaluate(() => el.click())` 是 JS 合成点击，**同样会被识别**，不要用。<br>页面内 `window.location.href = ...` 跳转可用（不新开标签），但 evaluate 会因导航抛异常，用 try/except 包住后单独复查 URL。<br>判断编辑器真正可用：`document.querySelectorAll('div.ProseMirror').length > 0`。 |
| 57 | **封面对话框点多组元素点错** | 页面存在多组 `.js_imagedialog`（已设封面态 / 空态），`.first()` 选到隐藏的那组，click 报 "element is not visible" | 用 `.js_cover_null_pop .js_imagedialog` 或 `.js_imagedialog:visible` 优先选可见组。已修 `_set_cover_final.py`。 |
| 58 | **`bring_to_front()` 在 Windows 挂起** | 调用后进程无输出、exit code 1 | 该调用在部分页面状态下会卡死。优先用 `evaluate()` / `locator.click()` 远程操作，不依赖前置激活。 |

| 59 | **封面图片库"找不到含 XX 的图"（实际图就在）** | `set_cover.py` 报找不到，但图库第一张就是它。弹窗列表是**懒渲染**：`sleep(6)` 时 `.weui-desktop-img-picker__img-title` 已存在但 `innerText` 为空 | 改 `wait_card()` 轮询 25s + `textContent`/`innerText` 双判定 + 必须 `height>0`；弹窗打开后再 `sleep(3)`。2026-12-04 实测一次通过 |
| 60 | **🔴 原创声明点「确定」无效（弹窗不关、永远未声明）** | `set_original.py` 取弹窗内**第一个** checkbox 勾协议 —— 那是「赞赏」开关。协议框没勾 → 点确定被前端拦下、状态恒为「未声明」 | 精确取 `input.weui-desktop-form__checkbox`；它在视口外时 `Locator.check` 报 "outside of the viewport" → 先 `scroll_into_view_if_needed` 再 `mouse.click` 它的 `<i>` 图标；**勾完必须回读 `checked===true` 才继续**，否则直接中止。确定按钮改用 `locator.click` |
| 61 | **阶段5 必崩：Playwright Sync API inside the asyncio loop** | 一次跑 `auto_gen.py`（阶段1→5）时，阶段4 结束后进程内残留 asyncio loop，`_ensure_editor_page()` 里再 `sync_playwright().start()` 抛异常 → 阶段5 直接 traceback，草稿没存 | 已改 `_ensure_editor_page()` 为**子进程探测**（调 `list_pages.py` 解析 URL/token），与主进程事件循环彻底隔离；进程内逻辑保留为 fallback。历史批次救火法：`python auto_gen.py --from 5`（新进程即可绕过） |

> 红线口诀：**能粘贴、能敲字、能真点 → 都安全；直接改 DOM、伪造事件 → 越线封号。**
>
> 上传口诀：**先查再传、传一次、等确认、不重试。** 素材库删不掉，重复上传是不可逆污染。

