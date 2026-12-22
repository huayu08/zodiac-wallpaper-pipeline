"""标准正文组装（固化流程 Step 7 核心）：
   清空正文 → 只从 壁纸/ 上传 12 张单张壁纸 → 逐条插认领文案 → 文末互动文案
   → 标题（来自 标题_*.md）→ 作者（关注👉）→ 存草稿。
   红线：绝不把封面图/参考图/合成图插进正文；标题/作者只从权威来源，不用旧的/临时的。

用法：
   python rebuild_draft_body.py [--batch <批次文件夹路径>]
   不传 --batch 时自动选 F:/WorkBuddyAssets/12星座壁纸/ 下最新修改的批次文件夹。

批次文件夹需含：
   - 壁纸/zodiac_01~12_*.png          （恰好 12 张单张壁纸）
   - 标题_*.md                         （第一行非标题行即最终标题）
   - captions.md                       （12 行认领文案，顺序=星座顺序）
   - 互动.md  （可选，缺省用模板 D 三段式：@@SAVE@@/@@SHARE@@/@@FOLLOW@@ 三段，见文末互动模板.md）
"""
import os, glob, re, sys, time, argparse, hashlib, ssl
import urllib.request
import pyperclip  # 剪贴板粘贴（Ctrl+V），绕开中文 insertText 被吞的竞态
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
ASSETS_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"
AUTHOR = "关注👉"

# ── 通用化参数（2026-10-14 新增；默认值 = 原「12 星座」行为，星座流水线完全不受影响）──
EXPECT_N = 12                 # 正文图片张数
IMG_PREFIX = "zodiac"         # 壁纸/ 下的文件名前缀（zodiac_01_*.png）
IMG_SEQ_RE = r"_(\d+)"        # 从文件名取序号的模式
SHARE_AFTER_IDX = 5           # ② 朋友圈扩散插在第几张图（0-based）的文案之后
VERIFY_KEYS = ["白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座",
               "天秤座", "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座"]
SEG_SAVE_KEYS = ["保存图片", "设为壁纸"]      # ① 首段关键词（选题库批次用 --seg-save-keys 覆盖）
SEG_SHARE_KEYS = ["朋友圈", "猜我哪个星座"]
SEG_FOLLOW_KEYS = ["设为星标", "每周三、周六更新"]

WALLPAPER_MIN_RATIO = 0.30   # 竖幅壁纸宽/高 下限
WALLPAPER_MAX_RATIO = 0.65   # 竖幅壁纸宽/高 上限（封面 2.35 远超，可识别误入）

# 期望画面比例（2026-10-14 起选题库批次统一 9:20 ≈ 0.45；None = 不做严格比例校验，兼容 12 星座老流程）
EXPECT_RATIO = None
EXPECT_RATIO_TOL = 0.05


def find_latest_batch():
    # 排除 _ 开头的整理/暂存目录（_清理暂存_*、_多余_*），否则会被误选成批次
    dirs = [d for d in glob.glob(os.path.join(ASSETS_ROOT, "*"))
            if os.path.isdir(d) and not os.path.basename(d).startswith(("_", "archive"))]
    if not dirs:
        return None
    return max(dirs, key=os.path.getmtime)


def find_editor(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "appmsg_edit" in pg.url:
                return pg
    return None


def parse_title(batch_dir):
    files = glob.glob(os.path.join(batch_dir, "标题_*.md"))
    if not files:
        return None
    # 批次目录里同时有 `标题_YYYY-MM-DD.md`（已重构）与 `标题_GPT原标题.md`（未重构）。
    # 原来直接取 files[0] 靠 glob 顺序 = 隐性依赖。显式优先含 4 位年份的那个（坑㊺ 同源）。
    dated = [f for f in files if re.search(r"20\d{2}", os.path.basename(f))]
    files = sorted(dated) if dated else sorted(files)
    with open(files[0], encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            # 去掉 markdown 加粗 ** 标记，保留《》
            s = s.strip("*").strip()
            return s
    return None


def parse_captions(batch_dir):
    path = os.path.join(batch_dir, "captions.md")
    if not os.path.exists(path):
        return None
    caps = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("//"):
                continue
            caps.append(s)
    return caps


def parse_interaction(batch_dir):
    """解析文末三段式互动文案（数据标准，模板 D）。

    支持的 互动.md 格式（带分段标记）：
        @@SAVE@@     ← ① 保存引导（放 12 张图之前）
        长按你那张 → 保存图片 → 设为壁纸
        ...
        @@SHARE@@    ← ② 朋友圈扩散（放第 6 张图之后）
        换上之后发个朋友圈试试...
        ...
        @@FOLLOW@@   ← ③ 关注沉淀（放文末底部）
        这周的你领走了，下周的呢？...

    无标记时整篇视为 ③ 关注沉淀（向后兼容旧稿），其余两段留空。
    返回 {'save':[...], 'share':[...], 'follow':[...]}（已去空行首尾，保留段内空行）。
    """
    path = os.path.join(batch_dir, "互动.md")
    if not os.path.exists(path):
        # 无 互动.md → 缺省用模板 D 三段式（与 references/文末互动模板.md 模板 D 对齐）
        return {
            "save": ["长按你那张 → 保存图片 → 设为壁纸",
                     "找不到高清原图的，文末有合集"],
            "share": ["换上之后发个朋友圈试试，配文我都帮你想好了：",
                      "「换了个新壁纸，猜我哪个星座」",
                      "看看有几个朋友能猜对"],
            "follow": ["这周的你领走了，下周的呢？",
                       "我是做十二星座壁纸的，每周三、周六更新",
                       "点右上角「···」→ 设为星标",
                       "不然新图推送了你也刷不到"],
        }
    seg = {"save": [], "share": [], "follow": []}
    cur = "follow"  # 无标记时默认落入 follow
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if s.strip() == "@@SAVE@@":
                cur = "save"; continue
            if s.strip() == "@@SHARE@@":
                cur = "share"; continue
            if s.strip() == "@@FOLLOW@@":
                cur = "follow"; continue
            seg[cur].append(s)
    # 去每段首尾空行（保留段内空行以维持排版）
    for k in seg:
        while seg[k] and seg[k][0].strip() == "":
            seg[k].pop(0)
        while seg[k] and seg[k][-1].strip() == "":
            seg[k].pop()
    return seg


def dismiss_overlays(page):
    """清掉会拦截点击的弹层（如「内容结构检测」警告）。

    红线（坑㉙）：**绝不点击弹层里的任何按钮** —— 曾经探索式点击导致文章被误发表。
    只用两种安全手段：真实按 Esc + 给可见弹层加 .stray-hide（CSS 隐藏，不触发任何业务逻辑）。
    """
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
    except Exception:
        pass
    try:
        n = page.evaluate("""() => {
            let n = 0;
            document.querySelectorAll(
              '.weui-desktop-dialog__wrp, .weui-desktop-mask, .weui-desktop-dialog, #js_vue_dialog'
            ).forEach(el => {
              if ((el.offsetWidth || el.offsetHeight) && !el.classList.contains('stray-hide')) {
                el.classList.add('stray-hide'); n++;
              }
            });
            if (!document.getElementById('stray-hide-style')) {
              const s = document.createElement('style');
              s.id = 'stray-hide-style';
              s.textContent = '.stray-hide{display:none !important;pointer-events:none !important;}';
              document.head.appendChild(s);
            }
            return n;
        }""")
        if n:
            print(f"[overlay] 隐藏了 {n} 个拦截弹层（未点击任何按钮）", flush=True)
        return n
    except Exception as e:
        print(f"[overlay] 清理异常: {e}", flush=True)
        return 0


def type_lines_top(page, lines, delay=15):
    """在正文最顶部插入多行文本（用于 ① 保存引导，须置于 12 张图之前）。"""
    page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        pm.focus();
        const r=document.createRange(); r.selectNodeContents(pm); r.collapse(true);
        const s=window.getSelection(); s.removeAllRanges(); s.addRange(r);
    }""")
    page.wait_for_timeout(200)
    # 预热：先敲一次 Enter 建立空段落，避免紧随焦点/选区后的首段被编辑器吞字
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    for ln in lines:
        if ln.strip():
            pyperclip.copy(ln)
            page.wait_for_timeout(80)
            page.keyboard.press("Control+v")
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
    page.keyboard.press("Enter")  # 与下方壁纸图留一个空段
    page.wait_for_timeout(150)


def type_lines_end(page, lines, delay=15):
    """在正文最末尾插入多行文本（用于 ③ 关注沉淀）。"""
    page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        pm.focus();
        const r=document.createRange(); r.selectNodeContents(pm); r.collapse(false);
        const s=window.getSelection(); s.removeAllRanges(); s.addRange(r);
    }""")
    page.wait_for_timeout(300)
    # 预热：先敲一次 Enter 建立空段落，避免紧随图/选区后的首段被编辑器吞字
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    for ln in lines:
        if ln.strip():
            pyperclip.copy(ln)
            page.wait_for_timeout(80)
            page.keyboard.press("Control+v")
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
    page.wait_for_timeout(1000)


def inline_verify(page, expected_title):
    """保存前对实时编辑器做强制校验,返回 (ok, fails)。

    🔴 2026-08-28 补丁:微信编辑器每张上传图自动双副本(原图+缩略 / 不同尺寸),
       ProseMirror 内 qpic 图数通常是 n*1.5~2n。改用「去重 src base == 12」判定。
    """
    data = page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        let pm = pms[pms.length-1];
        const imgs = Array.from(pm.querySelectorAll('img')).filter(im => (im.src||'').includes('qpic.cn'));
        // 取 src 基地址(去 ?query 后的 hash)做去重,排除微信多副本干扰
        const uniqSrcs = new Set(imgs.map(im => im.src.split('?')[0]));
        const dims = imgs.map(im => ({ r: im.naturalWidth && im.naturalHeight ? +(im.naturalWidth/im.naturalHeight).toFixed(3) : 0 }));
        const t = document.querySelector('#title'); const a = document.querySelector('#author');
        return { imgCount: imgs.length, uniqCount: uniqSrcs.size, dims,
                 bodyText:(pm.innerText||''),
                 titleVal: t? t.value : '', authorVal: a? a.value : '' };
    }""")
    fails = []
    # 图片数 = EXPECT_N(去重 src base,因为微信同图自动缓存多份)
    if data["uniqCount"] != EXPECT_N:
        fails.append(f"正文独立图片={data['uniqCount']}（应为{EXPECT_N}，去重后 qpicSrc 数）")
    for d in data["dims"]:
        if d["r"] > 1.5:
            fails.append(f"疑似封面/横图误入正文: ratio={d['r']}")
        elif not (0.30 <= d["r"] <= 0.65):
            fails.append(f"异常比例(非壁纸非封面?): ratio={d['r']}")
    # 严格比例校验（选题库批次用 --expect-ratio 0.45 传入 9:20；12 星座不传则跳过）
    if EXPECT_RATIO:
        off = [d["r"] for d in data["dims"]
               if not (EXPECT_RATIO - EXPECT_RATIO_TOL <= d["r"] <= EXPECT_RATIO + EXPECT_RATIO_TOL)]
        if off:
            fails.append(f"画幅比例不符：期望 {EXPECT_RATIO:.3f}±{EXPECT_RATIO_TOL}，"
                         f"越界 {len(off)}/{len(data['dims'])} 张 → {off}")
    if expected_title and data["titleVal"].strip() != expected_title.strip():
        fails.append(f"标题不符：正文='{data['titleVal']}' 期望='{expected_title}'")
    elif not data["titleVal"].strip():
        fails.append("标题为空")
    if data["authorVal"].strip() != AUTHOR:
        fails.append(f"作者不符：'{data['authorVal']}'（应为'{AUTHOR}'）")
    missing = [s for s in VERIFY_KEYS if s not in data["bodyText"]]
    if missing:
        fails.append(f"缺失认领文案关键词: {missing}")
    # 🔴 文末三段式校验（数据标准，模板 D）：三段关键词缺一不可
    seg_save   = SEG_SAVE_KEYS
    seg_share  = SEG_SHARE_KEYS
    seg_follow = SEG_FOLLOW_KEYS
    if not any(k in data["bodyText"] for k in seg_save):
        fails.append("① 保存引导缺失（应在 12 张图之前）")
    if not any(k in data["bodyText"] for k in seg_share):
        fails.append("② 朋友圈扩散缺失（应在第 6 张图之后）")
    if not any(k in data["bodyText"] for k in seg_follow):
        fails.append("③ 关注沉淀缺失（应在文末底部）")
    return (len(fails) == 0, fails)


def fetch_md5(url):
    """下载 qpic 图算 MD5（内容指纹），用于识别微信重复副本。"""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        req = urllib.request.Request(url, headers={
            "Referer": "https://mp.weixin.qq.com/", "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
            return hashlib.md5(r.read()).hexdigest()
    except Exception as e:
        return "ERR:" + str(e)[:40]


def qpic_index_of(page, src):
    """返回某 src 在正文 qpic 图序列中的下标（用于精确点击删除）。"""
    return page.evaluate("""(src) => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        const q = Array.from(pm.querySelectorAll('img')).filter(im=>(im.src||'').includes('qpic.cn'));
        const hit = q.find(im=>im.src===src);
        return hit ? q.indexOf(hit) : -1;
    }""", src)


def dedupe_body(page):
    """删除正文中内容重复的壁纸副本，保证唯一图数恰好 12。

    微信上传同图会生成 2 份独立素材(不同 URL/fileid、相同像素)。
    逐张串行上传已规避大部分竞态；此处作兜底：内容 MD5 去重，
    逆序点击选中重复图并 Delete，仅删图不伤文案。无重复则不下载。
    """
    srcs = page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        return Array.from(pm.querySelectorAll('img')).filter(im=>(im.src||'').includes('qpic.cn')).map(im=>im.src);
    }""")
    if len(srcs) <= EXPECT_N:
        print(f"[2.5] 正文 qpic 图={len(srcs)}（≤{EXPECT_N}，无需去重）")
        return len(srcs)
    seen = {}
    remove_srcs = []
    for s in srcs:
        h = fetch_md5(s)
        if h in seen:
            remove_srcs.append(s)
        else:
            seen[h] = True
    print(f"[2.5] 检测到 {len(remove_srcs)} 张重复副本，开始删除…")
    before = page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        return (pm.innerText||'').trim().length;
    }""")
    for s in reversed(remove_srcs):
        idx = qpic_index_of(page, s)
        if idx < 0:
            continue
        page.locator('div.ProseMirror[data-dedupe="1"] img[src*="qpic.cn"]').nth(idx).click()
        page.wait_for_timeout(250)
        page.keyboard.press("Delete")
        page.wait_for_timeout(400)
    after = page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        return (pm.innerText||'').trim().length;
    }""")
    if after < before:
        print(f"[2.5] 警告：删除副本后正文文案变短({before}→{after})，可能误删文字")
    remain = page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        return pm.querySelectorAll('img').filter(im=>(im.src||'').includes('qpic.cn')).length;
    }""")
    return remain


def file_md5(path):
    """本地文件内容 MD5（用于上传前与正文已有图做幂等比对）。"""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def body_qpic_srcs(page):
    """正文里所有 qpic 图的 src 列表（按文档顺序）。"""
    return page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror'); let pm = pms[pms.length-1];
        return Array.from(pm.querySelectorAll('img'))
                    .filter(im => (im.src||'').includes('qpic.cn'))
                    .map(im => im.src);
    }""")


def probe_upload_state(page):
    """探测微信上传态：正文 qpic 图 src 列表 + 是否仍在上传中。

    🔴 关键：图片在微信后台 loading 时，DOM 里还没有新图，
       但页面一定存在上传中指示器（进度条 / loading 类名）。
       只有「既没有新图、也没有上传中指示器」持续一段时间，
       才能判定这次上传真的失败了 —— 否则重复上传会污染素材库。
    """
    return page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror'); let pm = pms[pms.length-1];
        const srcs = Array.from(pm.querySelectorAll('img'))
                          .filter(im => (im.src||'').includes('qpic.cn'))
                          .map(im => im.src);
        // 上传中指示器：微信图片上传的进度条 / loading / 遮罩
        const UP_SEL = [
            '.js_uploading', '[class*=uploading]', '[class*=upload-progress]',
            '.weui-loading', '[class*=loading]', '.js_upload_progress',
            '[class*=progress]', '.media_uploading'
        ];
        let uploading = 0, matched = [];
        for (const s of UP_SEL) {
            const els = document.querySelectorAll(s);
            for (const el of els) {
                const st = getComputedStyle(el);
                if (el.offsetParent !== null && st.display !== 'none' && st.visibility !== 'hidden') {
                    uploading++;
                    if (matched.length < 3) matched.push(s);
                }
            }
        }
        return { srcs, uploading, matched };
    }""")


def wait_new_image(page, before_set, batch, idx, timeout=150):
    """严格等待本次上传在正文中确认出现一张新图。

    返回 (new_src|None, reason)
    - 出现新 src            → (src, 'OK')
    - 上传中                → 继续等（重置空闲计时）
    - 无新图且无上传中 ≥30s → (None, 'IDLE_TIMEOUT')，判定失败
    - 总超时                → (None, 'TIMEOUT')

    🔴 无论哪种失败，都只返回不重试。重试是素材库被重复图污染的元凶。
    """
    deadline = time.time() + timeout
    IDLE_LIMIT = 30          # 无新图且无上传中指示器的容忍时长
    last_active = time.time()
    while time.time() < deadline:
        st = probe_upload_state(page)
        new = [s for s in st["srcs"] if s not in before_set]
        if new:
            return new[0], "OK"
        if st["uploading"] > 0:
            last_active = time.time()
        elif time.time() - last_active > IDLE_LIMIT:
            shot = os.path.join(batch, f"_upload_fail_{idx:02d}.png")
            try:
                page.screenshot(path=shot)
            except Exception:
                shot = "(截图失败)"
            print(f"[!] #{idx:02d} 上传后 {IDLE_LIMIT}s 内既无新图也无上传中状态，"
                  f"判定失败。截图：{shot}")
            return None, "IDLE_TIMEOUT"
        time.sleep(2)
    shot = os.path.join(batch, f"_upload_timeout_{idx:02d}.png")
    try:
        page.screenshot(path=shot)
    except Exception:
        shot = "(截图失败)"
    print(f"[!] #{idx:02d} 等待新图总超时({timeout}s)。截图：{shot}")
    return None, "TIMEOUT"


def main():
    global EXPECT_N, IMG_PREFIX, SHARE_AFTER_IDX, VERIFY_KEYS, SEG_SAVE_KEYS, SEG_SHARE_KEYS, SEG_FOLLOW_KEYS
    global EXPECT_RATIO, EXPECT_RATIO_TOL
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default=None)
    ap.add_argument("--count", type=int, default=12, help="正文图片张数（默认 12）")
    ap.add_argument("--prefix", default="zodiac", help="壁纸/ 文件名前缀（默认 zodiac）")
    ap.add_argument("--verify-keys", default=None,
                    help="正文必须出现的关键词，逗号分隔；传空串 '' 关闭校验（默认 12 星座）")
    ap.add_argument("--seg-save-keys", default=None, help="① 首段校验关键词，逗号分隔（默认 保存图片,设为壁纸）")
    ap.add_argument("--seg-share-keys", default=None, help="② 朋友圈扩散校验关键词，逗号分隔")
    ap.add_argument("--seg-follow-keys", default=None, help="③ 关注沉淀校验关键词，逗号分隔")
    ap.add_argument("--expect-ratio", type=float, default=None,
                    help="期望宽高比（9:20 传 0.45）；不传则不校严格比例（兼容 12 星座）")
    ap.add_argument("--expect-ratio-tol", type=float, default=0.05, help="比例容差，默认 ±0.05")
    ap.add_argument("--share-after", default=None,
                    help="② 朋友圈扩散插在第几张图之后（1-based）；传 end 表示全部图之后；不传=居中（旧行为）")
    args = ap.parse_args()

    EXPECT_N = args.count
    IMG_PREFIX = args.prefix
    SHARE_AFTER_IDX = (EXPECT_N - 1) // 2
    # 2026-10-16 新增：库第七节的结构是「开头3句 → 图区(连续) → 结尾固定句」，
    # ②分享段属项目附加，插在图区中间会把「正文图片区」切断；--share-after end 可把它移到图区之后。
    # 不传该参数时行为与旧版完全一致（居中），不影响 12 星座等既有批次。
    if args.share_after is not None:
        v = str(args.share_after).strip().lower()
        if v in ("end", "last", "-1"):
            SHARE_AFTER_IDX = EXPECT_N - 1
        else:
            SHARE_AFTER_IDX = max(0, min(EXPECT_N - 1, int(v) - 1))
        print(f"[init] ② 朋友圈扩散改为插在第 {SHARE_AFTER_IDX + 1} 张图之后")
    if args.verify_keys is not None:
        VERIFY_KEYS = [x.strip() for x in args.verify_keys.split(",") if x.strip()]
    if args.seg_save_keys is not None:
        SEG_SAVE_KEYS = [x.strip() for x in args.seg_save_keys.split(",") if x.strip()]
    if args.seg_share_keys is not None:
        SEG_SHARE_KEYS = [x.strip() for x in args.seg_share_keys.split(",") if x.strip()]
    if args.seg_follow_keys is not None:
        SEG_FOLLOW_KEYS = [x.strip() for x in args.seg_follow_keys.split(",") if x.strip()]
    if args.expect_ratio is not None:
        EXPECT_RATIO = args.expect_ratio
        EXPECT_RATIO_TOL = args.expect_ratio_tol
        print(f"[init] 严格比例校验开启：{EXPECT_RATIO:.3f} ± {EXPECT_RATIO_TOL}")

    batch = args.batch or find_latest_batch()
    if not batch or not os.path.isdir(batch):
        print("NO_BATCH_DIR:", batch); sys.exit(2)
    wall_dir = os.path.join(batch, "壁纸")
    print(f"[init] 批次: {batch}")

    title = parse_title(batch)
    captions = parse_captions(batch)
    interaction = parse_interaction(batch)
    if not title:
        print("ERROR: 找不到 标题_*.md 或解析失败"); sys.exit(2)
    if not captions or len(captions) != EXPECT_N:
        print(f"ERROR: captions.md 必须恰好 {EXPECT_N} 行，当前 {len(captions) if captions else 0}"); sys.exit(2)

    images = sorted(
        [f for f in glob.glob(os.path.join(wall_dir, "%s_*.png" % IMG_PREFIX))
         if re.search(IMG_SEQ_RE + r".*\.png$", os.path.basename(f))],
        key=lambda f: int(re.search(IMG_SEQ_RE, os.path.basename(f)).group(1)),
    )[:EXPECT_N]
    if len(images) != EXPECT_N:
        print(f"ERROR: 壁纸/ 需要恰好 {EXPECT_N} 张（前缀 {IMG_PREFIX}_），当前 {len(images)}"); sys.exit(2)

    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP)
    page = find_editor(browser)
    if not page:
        print("NO_MP_EDIT"); p.stop(); sys.exit(2)
    page.bring_to_front()
    page.wait_for_timeout(1500)

    # ── 0.5 校验编辑器与批次匹配（防串台，坑⑩）──
    # 多个 appmsg_edit 标签页同时打开时 find_editor 可能取到别的批次的编辑器；
    # 若编辑器标题非空且与本批标题对不上，立即中止，避免把文案写进错误草稿
    cur_title = page.evaluate("() => { const t=document.querySelector('#title'); return t ? t.value.trim() : ''; }")
    if cur_title and cur_title not in title and title not in cur_title:
        print(f"ERROR: 当前编辑器标题是别的批次 '{cur_title[:30]}'，期望本批 '{title[:30]}'。")
        print("       请先切换到本批次编辑页再重跑。")
        p.stop()
        sys.exit(3)

    # ── 0.8 幂等预检（必须在清空正文之前！）──
    # 🔴 重跑是素材库被重复图污染的主要场景：脚本中途失败 → 重跑 → 清空正文 →
    #    又传一遍 12 张 → 素材库又多 12 个重复素材。
    #    因此在清空之前先比对：若正文已含本批次全部 12 张壁纸，直接跳过清空+上传。
    local_fps = {img: file_md5(img) for img in images}
    body_fp = {}
    for s in body_qpic_srcs(page):
        h = fetch_md5(s)
        if not h.startswith("ERR:"):
            body_fp[h] = s
    matched = [img for img in images if local_fps[img] in body_fp]
    if len(matched) == EXPECT_N:
        print(f"[0.8] 正文已含本批次全部 {EXPECT_N} 张壁纸 → 跳过清空与上传（幂等，零重复上传）")
        page.evaluate("""() => {
            const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
            pm.setAttribute('data-dedupe','1');
        }""")
        skip_upload = True
    else:
        print(f"[0.8] 正文含本批壁纸 {len(matched)}/{EXPECT_N} → 走清空+上传流程")
        skip_upload = False

    # ── 1. 清空正文（彻底：循环删除 + innerHTML 兜底）──
    ac = {"imgs": 1, "txt": 1}
    for attempt in range(4):
        if skip_upload:
            break
        page.evaluate("""() => {
            const pms = document.querySelectorAll('div.ProseMirror');
            let pm = pms[pms.length-1]; pm.focus();
            const r = document.createRange(); r.selectNodeContents(pm);
            const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
        }""")
        page.wait_for_timeout(250)
        page.keyboard.press("Delete")
        page.wait_for_timeout(250)
        page.keyboard.press("Control+a")
        page.wait_for_timeout(150)
        page.keyboard.press("Backspace")
        page.wait_for_timeout(400)
        ac = page.evaluate("""() => {
            const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
            return { imgs: pm.querySelectorAll('img').length, txt: (pm.innerText||'').trim().length };
        }""")
        if ac["imgs"] == 0 and ac["txt"] == 0:
            break
    if not skip_upload and (ac["imgs"] > 0 or ac["txt"] > 0):
        # 兜底：直接置空 DOM 并派发 input 通知编辑器（仅清空用）
        page.evaluate("""() => {
            const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
            pm.innerHTML='<p></p>'; pm.dispatchEvent(new InputEvent('input',{bubbles:true}));
        }""")
        page.wait_for_timeout(500)
        ac = page.evaluate("""() => {
            const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
            return { imgs: pm.querySelectorAll('img').length, txt: (pm.innerText||'').trim().length };
        }""")
    print(f"[1] 清空后 imgs={ac['imgs']} txt={ac['txt']}")

    # ── 2. 逐张串行上传 12 张单张壁纸 ──
    # 🔴 2026-08-28 根因修复：批量 set_input_files(12) 会触发微信批量上传竞态，
    #    前 10 张被重传一次 → 正文出现 22 张(10 重复)。改逐张串行上传，规避竞态。
    if not skip_upload:
        page.evaluate("""() => {
            const els = Array.from(document.querySelectorAll('button,[role=button],div,span'));
            for (const el of els) { if ((el.textContent||'').trim()==='图片' && el.offsetParent!==null){ el.click(); return; } }
        }""")
        page.wait_for_timeout(1000)

    def trigger_upload_button():
        page.evaluate("""() => {
            const els = Array.from(document.querySelectorAll('*'));
            for (const el of els) { if ((el.textContent||'').trim()==='从本地上传' && el.offsetParent!==null){ el.click(); return; } }
        }""")

    # 🔴 2026-08-30 根因修复（重复上传污染素材库）：
    #    旧实现三重缺陷叠加 ——
    #      a) set_input_files 抛异常就重试 3 次，异常≠失败（可能微信仍在 loading）；
    #      b) 第一条路径失败立刻换 file_chooser 再传一遍，同一文件传 2 次；
    #      c) 等待只数图片数量，loading 期间数量没涨就静默跳过，计数错位。
    #    每次上传都会在微信「素材库」生成一个独立素材，正文可去重但素材库无法回滚，
    #    于是素材库堆积大量重复图。
    #    新策略：上传前指纹查重（幂等）→ 单次上传 → 严格确认（感知 loading）→ 失败即中止。

    # 2.0 正文已有图的内容指纹（上传前比对用）
    #    幂等命中时直接复用 0.8 预检算好的指纹，避免重复下载正文图片
    if skip_upload:
        existing_fp = dict(body_fp)
        print(f"[2.0] 幂等命中：复用预检指纹 {len(existing_fp)} 张，本次零上传")
    else:
        print("[2.0] 采集正文已有图指纹（幂等查重）…")
        existing_fp = {}
        for s in body_qpic_srcs(page):
            h = fetch_md5(s)
            if not h.startswith("ERR:"):
                existing_fp[h] = s
        print(f"[2.0] 正文已有独立图 {len(existing_fp)} 张")

    uploaded = 0
    confirmed = []          # 本次确认上传到正文的 src（按序）
    for idx, img in enumerate(images, start=1):
        name = os.path.basename(img)

        # 2.1 幂等：本图内容已在正文 → 直接跳过，绝不重复上传
        local_fp = local_fps[img]
        if local_fp in existing_fp:
            confirmed.append(existing_fp[local_fp])
            uploaded = len(confirmed)
            print(f"[2] #{idx:02d} 正文已存在同内容图，跳过上传（幂等）: {name}")
            continue

        # 2.2 单次上传：只走一条路径，失败不重试
        before = set(body_qpic_srcs(page))
        ok = False
        try:
            fi = page.locator("input[type=file]").first
            fi.set_input_files(img, timeout=20000)
            ok = True
        except Exception as e1:
            # 异常不代表失败。先确认是否已上传成功，未成功才走第二条路径（仅一次）
            print(f"[2] #{idx:02d} set_input_files 异常({str(e1)[:60]})，先确认是否已上传…")
            new_src, reason = wait_new_image(page, before, batch, idx, timeout=45)
            if new_src:
                confirmed.append(new_src)
                existing_fp[local_fp] = new_src
                uploaded = len(confirmed)
                print(f"[2] #{idx:02d} 异常但已上传成功（{reason}），不重复上传: {name}")
                continue
            try:
                with page.expect_file_chooser(timeout=12000) as fc_info:
                    trigger_upload_button()
                fc_info.value.set_files([img])
                ok = True
                print(f"[2] #{idx:02d} 改用 file_chooser 上传")
            except Exception as e2:
                print(f"[!] #{idx:02d} 上传通道均失败({str(e2)[:60]})，中止（不重试）")
                p.stop(); sys.exit(4)
        if not ok:
            p.stop(); sys.exit(4)

        # 2.3 严格确认：等新图真正出现在正文（能感知微信后台 loading）
        new_src, reason = wait_new_image(page, before, batch, idx, timeout=150)
        if not new_src:
            print(f"[!] #{idx:02d} 上传未确认({reason})，中止。")
            print(f"    请查看截图手动确认后，再重跑本脚本（已上传的图会被幂等跳过，不会重复）。")
            p.stop(); sys.exit(4)

        confirmed.append(new_src)
        existing_fp[local_fp] = new_src
        uploaded = len(confirmed)
        print(f"[2] 已上传 {uploaded}/{EXPECT_N}  [{reason}]  {name}")

    if uploaded != EXPECT_N:
        print(f"[!] 确认上传数={uploaded}（应为{EXPECT_N}），中止。"); p.stop(); sys.exit(4)
    if not skip_upload:
        page.wait_for_timeout(15000)  # 沉降：等待任何在途副本插入完成 + 微信服务端处理完最后一张

    # ── 2.4 尾保护（2026-09-13 修复）──
    # 现象：12 张上传确认后，后续在图中插入文案（尤其第 6 张后的多行 ② 朋友圈扩散）时，
    #      末张图片被编辑器静默吞掉（实测 12→11，且只在插入文案瞬间发生）。
    # 根因推测：末张图作为文档最后一个 block 且尚未被服务端完全处理，重渲染时被丢弃。
    # 解法：上传后先在末张图之后补一个空段落（让末张图不再是终结点），再进入文案插入。
    try:
        page.evaluate("""() => {
            const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
            pm.focus();
            const r=document.createRange(); r.selectNodeContents(pm); r.collapse(false);
            const s=window.getSelection(); s.removeAllRanges(); s.addRange(r);
        }""")
        page.wait_for_timeout(300)
        page.keyboard.press("Enter")
        page.wait_for_timeout(1200)
        n_after = len(body_qpic_srcs(page))
        print(f"[2.4] 尾保护已插入空段落，正文 qpic 图={n_after}")
        if n_after < EXPECT_N:
            print(f"[!] 尾保护阶段图片数异常={n_after}（应为{EXPECT_N}），中止。")
            print("    请重跑本脚本（已上传的图会被幂等跳过，不会重复上传）。")
            p.stop(); sys.exit(4)
    except Exception as e:
        print(f"[2.4] 尾保护跳过: {e}")


    # ── 2.5 去重安全网：若正文唯一壁纸 >12（仍有重复副本），按内容 MD5 删除多余 DOM 节点 ──
    # 给正文 ProseMirror 打临时标记，确保去重/文案定位都作用于正确的容器
    page.evaluate("""() => {
        const pms=document.querySelectorAll('div.ProseMirror'); let pm=pms[pms.length-1];
        pm.setAttribute('data-dedupe','1');
    }""")
    final = dedupe_body(page)
    print(f"[2.5] 去重后正文唯一壁纸={final}")

    # ── 2.6 ① 保存引导（数据三段式，须置于 12 张图之前）──
    if interaction.get("save"):
        type_lines_top(page, interaction["save"])
        print("[2.6] ① 保存引导已插入（12 张图之前）")
    else:
        print("[2.6] 无保存引导段，跳过")

    # ── 3. 逐条插认领文案（真实点击图后+ArrowRight 退出选区+键盘输入）──
    for i, cap in enumerate(captions):
        # 每张之前先清一次拦截弹层（粘贴/输入会触发「内容结构检测」警告，挡住点击）
        dismiss_overlays(page)
        # 定位：滚到第 i 张 qpic 图
        ok = page.evaluate("""(idx) => {
            const pms = document.querySelectorAll('div.ProseMirror');
            let pm = pms[pms.length-1]; pm.focus();
            const imgs = Array.from(pm.querySelectorAll('img')).filter(im => (im.src||'').includes('qpic.cn'));
            if (idx >= imgs.length) return 'NO_IMG';
            imgs[idx].scrollIntoView({block:'center'});
            return 'OK';
        }""", i)
        if ok != 'OK':
            print(f"[3] #{i} 定位失败: {ok}"); continue
        # 真实点击该图（校准编辑器真实选区；JS setStartAfter 置光标后粘贴会误删后续图片）
        clicked = False
        for attempt in (1, 2):
            try:
                page.locator('div.ProseMirror[data-dedupe="1"] img[src*="qpic.cn"]').nth(i).click(timeout=12000)
                clicked = True
                break
            except Exception as e:
                print(f"[3] #{i} 点击被挡（第 {attempt} 次）→ 清弹层重试", flush=True)
                dismiss_overlays(page)
                page.wait_for_timeout(600)
        if not clicked:
            print(f"[3] #{i} 点击失败，跳过该张文案", flush=True)
            continue
        page.wait_for_timeout(250)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(250)
        # 剪贴板粘贴（真人式 Ctrl+V）：中文 insertText 前几字符会被编辑器吞掉（时序竞态），
        # 粘贴是单次 paste 事件，无逐字吞问题
        pyperclip.copy(cap)
        page.keyboard.press("Control+v")
        page.wait_for_timeout(300)
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        if (i + 1) % 4 == 0 or i == len(captions) - 1:
            print(f"[3] 文案 {i+1}/{len(captions)}")
        # ② 朋友圈扩散：插在正中那张图（SHARE_AFTER_IDX）的认领文案之后
        if i == SHARE_AFTER_IDX and interaction.get("share"):
            # 🔴 2026-09-13 修复：原实现在此多按了一次 ArrowRight（想"退出图片选区"），
            #    但此时光标已在第 6 条文案后的空段落里，ArrowRight 会跨入下一块（第 7 张图）
            #    并使其成为选区 → 随后的粘贴直接替换掉第 7 张图（实测正文丢掉 zodiac_07_天秤座，
            #    导致 7~11 条文案整体错位、末条无图）。此处直接就地粘贴，不再按 ArrowRight。
            n_before_share = len(body_qpic_srcs(page))
            dismiss_overlays(page)
            for ln in interaction["share"]:
                if ln.strip():
                    pyperclip.copy(ln)
                    page.wait_for_timeout(80)
                    page.keyboard.press("Control+v")
                    page.wait_for_timeout(200)
                page.keyboard.press("Enter")
                page.wait_for_timeout(180)
            n_after_share = len(body_qpic_srcs(page))
            if n_after_share < n_before_share:
                print(f"[!] ② 插入后正文图片数下降：{n_before_share}→{n_after_share}，可能有图被吞，请检查。")
            print(f"[3+] ② 朋友圈扩散已插入（第 {SHARE_AFTER_IDX+1} 张图之后）")
    print("[3] 认领文案全部插入")

    # ── 4. 文末互动（③ 关注沉淀，置文末底部）──
    if interaction.get("follow"):
        type_lines_end(page, interaction["follow"])
        print("[4] ③ 关注沉淀已插入（文末底部）")
    else:
        print("[4] 无关注沉淀段，跳过")

    # ── 5. 标题（点击可见标题区 → 站点 handler 聚焦隐藏 #title → 键盘输入）──
    # #title 是 visibility:hidden、height=0 的镜像层，JS focus 会失效（标题会被敲进正文）；
    # 必须真实点击可见容器 .js_title_main 触发站点聚焦逻辑
    dismiss_overlays(page)
    page.locator('.js_title_main').first.click()
    page.wait_for_timeout(400)
    page.keyboard.press("Control+a")
    page.wait_for_timeout(150)
    page.keyboard.type(title, delay=20)
    page.wait_for_timeout(400)
    print(f"[5] 标题已填: {title[:30]}...")

    # ── 6. 作者 ──
    try:
        a = page.locator('#author')
        if a.count() > 0:
            page.evaluate("() => document.querySelector('#author').focus()")
            page.wait_for_timeout(200)
            page.keyboard.press("Control+a")
            page.keyboard.type(AUTHOR, delay=15)
            print(f"[6] 作者已填: {AUTHOR}")
    except Exception as e:
        print(f"[6] 作者跳过: {e}")

    # ── 6.5 强制验收（保存前，未通过绝不保存）──
    ok, fails = inline_verify(page, title)
    if not ok:
        print("[!] 验收未通过，不保存草稿：")
        for f in fails:
            print("   - " + f)
        page.wait_for_timeout(1500)
        print("REBUILD_DONE_BUT_NOT_SAVED")
        p.stop()
        return
    print("[6.5] 验收通过，继续保存")

    # ── 7. 存草稿 ──
    dismiss_overlays(page)
    saved = False
    for t in ["保存为草稿", "保存草稿", "存草稿箱"]:
        btn = page.locator(f"text={t}")
        if btn.count() > 0:
            try:
                btn.first.scroll_into_view_if_needed(); page.wait_for_timeout(400)
                btn.first.click(timeout=5000); saved = True
                print(f"[7] 保存: {t}"); break
            except Exception as e:
                print(f"  保存失败: {e}")
    if not saved:
        # 不用 DOM 注入点击（核心规则 #7，封号风险）→ 清弹层后用真实点击再试一轮
        dismiss_overlays(page)
        for sel in ['button:has-text("保存为草稿")', 'a:has-text("保存为草稿")',
                    'button:has-text("保存草稿")', 'button:has-text("保存")']:
            loc = page.locator(sel).first
            if loc.count():
                try:
                    loc.scroll_into_view_if_needed(); page.wait_for_timeout(300)
                    loc.click(timeout=8000)
                    saved = True
                    print(f"[7] 保存(真实点击重试): {sel}")
                    break
                except Exception as e:
                    print(f"  保存重试失败 {sel}: {e}")
    if not saved:
        print("[7] ❌ 保存失败：请人手动在编辑器页点「保存为草稿」"
              "（AI 不做 DOM 注入点击，规避封号风险）", flush=True)
    page.wait_for_timeout(4000)
    print("REBUILD_DONE")
    p.stop()


if __name__ == "__main__":
    main()
