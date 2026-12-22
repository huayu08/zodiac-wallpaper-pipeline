# -*- coding: utf-8 -*-
"""宫格正文版式（默认 4 行 × 3 列 = 12 张，图间无文字）· 生成 + 预览 + 粘贴进公众号编辑器。

🔴 2026-10-27 老板拍板为**默认主路径**（替代 rebuild_draft_body.py 的长图版）。

背景：
    旧版正文 = 12 张全宽竖图 + 12 条认领文案 + 三段式 ≈ 10900px ≈ 13.7 屏。
    读者根本滑不到底部的广告位 → 广告曝光严重不足（阅读长期卡在 100 出头）。
    新版正文 = 12 张竖图排成 4 行 3 列，图与图之间零文字，末尾一句互动引导
             ≈ 1033px ≈ 1.3 屏 → 广告位从第 14 屏挪到第 2 屏。

为什么必须是「粘贴 HTML」：
    公众号编辑器（ProseMirror）原生不支持多列布局，键盘/上传都做不出并排三列。
    秀米 / 135 / 蚂蚱 等排版工具的做法都是：把带 inline style 的 <section> 富文本放进剪贴板，
    用户 Ctrl+V 粘进编辑器。本脚本完全走这条路。

红线（与 auto_gen / rebuild_draft_body 一致）：
    只做「真实键盘 Ctrl+A / Ctrl+C / Ctrl+V」和「真实点击」。
    绝不 el.value= / innerHTML= / execCommand / dispatchEvent 伪造输入。

命令：
    python grid_body.py render --batch <批次目录> [--start 1] [--count 12] [--cols 3]
        → 生成 fragment.html（纯微信片段，Ctrl+A/C 复制用）

    python grid_body.py mock   --batch <批次目录> [...]
        → 生成 mock.html（手机框预览，含正文长度对比）

    python grid_body.py paste  --batch <批次目录> [--start 1] [--count 12] [--cols 3] [--no-save]
        → 需已启动 Chrome CDP + 已登录 + 已打开一个空的 appmsg_edit 编辑页。
          1) 逐张上传 N 张壁纸，收集 qpic 地址
          2) 用 qpic 地址重建 N 宫格 HTML（本地 fragment.html）
          3) 新开标签打开 fragment.html → 真实 Ctrl+A / Ctrl+C
          4) 回到编辑页 → 清空正文 → 真实 Ctrl+V
          5) 校验（图数 / 每行 3 张 / 无文字）→ 填标题作者 → 存草稿
"""
import os
import re
import sys
import glob
import time
import json
import argparse
import subprocess

CDP = "http://127.0.0.1:9222"
ASSETS_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"
OUT_DIR = r"F:\WorkBuddyAssets\12星座壁纸\_六宫格模板"

# 单格样式（照抄蚂蚱/公众号实际渲染出来的写法，最大化兼容）
# ── 尺寸 ──────────────────────────────────────────────────────────────
# 🔴 关键：微信粘贴时会把 img 的 width:100% 改写成一个**固定像素**（按源页面的渲染宽度算），
#    且会剥掉 !important。所以「百分比 + flex:1」在手机上会因机型宽度不同而出现空隙或被裁边。
#    解法：整块用固定像素、整体居中 —— 任何机型都长得一模一样。
#    GRID_W 取 343 = 375 屏 - 左右各 16px 正文留白（微信正文常见宽度）。
GRID_W = 343
CELL_GAP = 10
CELL_W = round((GRID_W - CELL_GAP * 2) / 3.0, 2)      # 107.67

S_PAGE_OPEN = '<section style="width:%dpx;margin:0 auto;overflow:hidden;">' % GRID_W
# 注意：这里留一个 %d 给「行间距」，调用时才填
S_ROW_OPEN = ('<section style="display:flex;flex-flow:row;justify-content:flex-start;'
              'align-items:flex-start;width:%dpx;margin:%%dpx auto 0 auto;">' % GRID_W)


# 文末极短文字（不夹在图中间，只在广告位之前，控制在 2 行内）
S_TAIL_LINE = ('<section style="margin-top:14px;text-align:center;font-size:13px;'
               'line-height:1.9;color:#6b6470;">%s</section>')
# 2026-11-02 老板定稿：正文末尾只留一句极短互动引导（一行放下，不折行）。
# 原两行功能提示（长按保存 + 更新周期）已撤，老板要求「简短、引导互动」。
DEFAULT_TAIL = [
    "取图点赞/吱一声呗，你的互动是我更新的动力✨",
]


# ────────────────────────── 通用 ──────────────────────────
def find_latest_batch():
    dirs = [d for d in glob.glob(os.path.join(ASSETS_ROOT, "*"))
            if os.path.isdir(d) and not os.path.basename(d).startswith(("_", "archive"))]
    return max(dirs, key=os.path.getmtime) if dirs else None


def pick_images(batch, start=1, count=12, prefix="zodiac"):
    # 2026-11-27 加：非星座线（如 IP 日历壁纸）的成品目录叫「成品」，不是「壁纸」。
    # 先按老路径找，找不到再回落，老行为完全不变。
    files = []
    for sub in ("壁纸", "成品"):
        wall = os.path.join(batch, sub)
        files = [f for f in glob.glob(os.path.join(wall, "%s_*.png" % prefix))
                 if re.search(r"_(\d+)", os.path.basename(f))]
        if files:
            break
    files.sort(key=lambda f: int(re.search(r"_(\d+)", os.path.basename(f)).group(1)))
    return files[start - 1:start - 1 + count]


def build_grid_html(srcs, cols=3, row_gap=10, cell_gap=10, tail=None):
    """把 N 个图片地址排成「每行 cols 个」的微信兼容片段，可选文末极短文字。

    srcs 可以是本地 file:/// 地址（预览）或 qpic 地址（真粘贴）——结构完全一致。
    tail 传字符串列表时追加在全部图片之后（即广告位之前），每项一行，最多建议 2 行。
    """
    if not srcs:
        raise ValueError("srcs 为空")
    cell_w = round((GRID_W - cell_gap * (cols - 1)) / float(cols), 2)
    cell_tpl = ('<section style="flex:0 0 auto;width:' + str(cell_w) +
                'px;border-radius:10px;overflow:hidden;margin-right:' + str(cell_gap) + 'px;">')
    cell_last = ('<section style="flex:0 0 auto;width:' + str(cell_w) +
                 'px;border-radius:10px;overflow:hidden;">')
    img_open = ('<img style="width:' + str(cell_w) +
                'px;max-width:100%;height:auto;vertical-align:bottom;display:block;" src="')

    out = [S_PAGE_OPEN]
    for r in range(0, len(srcs), cols):
        row = srcs[r:r + cols]
        out.append(S_ROW_OPEN % (0 if r == 0 else row_gap))
        for i, s in enumerate(row):
            # 统一 gap：除末格外每格只给 margin-right，避免「首格 20px / 中格 10px」的不对称
            cell = cell_last if i == len(row) - 1 else cell_tpl
            out.append(cell + img_open + s + '">' + "</section>")
        out.append("</section>")
    for ln in (tail or []):
        if ln.strip():
            out.append(S_TAIL_LINE % ln.strip())
    out.append("</section>")
    return "".join(out)


def file_url(path):
    p = os.path.abspath(path).replace("\\", "/")
    from urllib.parse import quote
    return "file:///" + quote(p, safe="/:")


PAGE_TMPL = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>%s</title>
<style>html,body{margin:0;padding:0;background:#fff;}
body{width:375px;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;}
</style></head><body>%s</body></html>"""


def cmd_render(args):
    batch = args.batch or find_latest_batch()
    imgs = pick_images(batch, args.start, args.count, args.prefix)
    if not imgs:
        raise SystemExit("NO_IMAGE in %s" % batch)
    srcs = [file_url(p) for p in imgs]
    tail = resolve_tail(args)

    os.makedirs(OUT_DIR, exist_ok=True)
    frag = os.path.join(OUT_DIR, "fragment%s.html" % (("_" + args.tag) if args.tag else ""))
    with open(frag, "w", encoding="utf-8") as f:
        f.write(PAGE_TMPL % ("fragment", build_grid_html(srcs, args.cols, tail=tail)))
    print("FRAGMENT=%s  n=%d" % (frag, len(srcs)))
    for p in imgs:
        print("   %s" % os.path.basename(p))
    return frag


# ────────────────────────── 手机框预览 ──────────────────────────
MOCK_CSS = """
*{box-sizing:border-box;}
body{margin:0;padding:28px;background:#f4f5f7;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:#1a1a1a;}
.wrap{display:flex;gap:34px;align-items:flex-start;}
.phone{width:375px;background:#fff;border-radius:26px;box-shadow:0 10px 34px rgba(0,0,0,.13);overflow:hidden;flex:none;}
.status{height:30px;display:flex;align-items:center;justify-content:space-between;padding:0 16px;font-size:11px;color:#999;border-bottom:1px solid #f0f0f0;}
.hd{padding:14px 16px 6px;}
.hd h1{font-size:19px;line-height:1.45;margin:0 0 6px;font-weight:600;}
.meta{font-size:12px;color:#9aa0a6;}
.ad{margin:8px 3px 0;height:120px;background:#fafafa;border:1px dashed #c9ced6;border-radius:10px;
    display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;color:#98a0aa;font-size:12px;}
.ad b{color:#5b6472;font-size:13px;}
.side{flex:1;min-width:360px;padding-top:6px;}
.side h2{font-size:15px;margin:0 0 4px;font-weight:600;}
.side .sub{font-size:12px;color:#9aa0a6;margin:0 0 20px;}
.hb{margin-bottom:14px;}
.hb .lb{display:flex;justify-content:space-between;font-size:12.5px;color:#4a5260;margin-bottom:6px;}
.hb .track{height:16px;background:#eceef2;border-radius:8px;overflow:hidden;}
.hb .fill{height:100%;border-radius:8px;}
.hb .fill.old{width:100%;background:linear-gradient(90deg,#dfe3ea,#c3cad6);}
.hb .fill.new{width:5%;min-width:10px;background:linear-gradient(90deg,#ff9db8,#f2638c);}
.legend{display:flex;align-items:center;gap:6px;font-size:12px;color:#8a929c;margin-top:18px;}
.legend i{width:16px;height:9px;border-radius:2px;display:inline-block;
  background:repeating-linear-gradient(45deg,#ffd9e2,#ffd9e2 3px,#fff 3px,#fff 6px);border:1px solid #f6c3d1;}
"""

MOCK_TMPL = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>正文版式预览</title><style>%s</style></head><body>
<div class="wrap">
  <div class="phone">
    <div class="status"><span>9:41</span><span>公众号文章 · 375px</span></div>
    <div class="hd"><h1>%s</h1><div class="meta">关注👉　2026-10-27</div></div>
    <div id="grid">%s</div>
    <div class="ad"><b>底部广告位</b><span>滑到文章末才计曝光</span></div>
    <div style="height:16px"></div>
  </div>
  <div class="side">
    <h2>正文总长度对比</h2>
    <p class="sub">单位：手机屏幕数（按 375×800 视口折算）</p>
    <div class="hb">
      <div class="lb"><span>旧版：12 张全宽竖图 + 12 条文案 + 三段式</span><b>13.7 屏 · 10924px</b></div>
      <div class="track"><div class="fill old"></div></div>
    </div>
    <div class="hb">
      <div class="lb"><span>新版：%d 行 × %d 列 %d 张图 + 文末 %d 行字</span><b id="nv">计算中</b></div>
      <div class="track"><div class="fill new" id="nb"></div></div>
    </div>
    <div class="legend"><i></i><span>粉色 = 新版正文，灰色 = 旧版；越短越早看到底部广告</span></div>
  </div>
</div>
<script>
window.addEventListener('load', function(){
  var g = document.getElementById('grid');
  var h = Math.round(g.getBoundingClientRect().height);
  var s = h / 800;
  document.getElementById('nv').textContent = s.toFixed(2) + ' 屏 · ' + h + 'px';
  document.getElementById('nb').style.width = Math.max(0.8, s / 13.7 * 100) + '%%';
});
</script>
</body></html>"""


def cmd_mock(args):
    tag = "_" + args.tag if getattr(args, "tag", "") else ""
    frag_path = os.path.join(OUT_DIR, "fragment%s.html" % tag)
    if not os.path.exists(frag_path):
        raise SystemExit("先跑 render 生成 fragment%s.html" % tag)
    with open(frag_path, encoding="utf-8") as f:
        html = f.read()
    m = re.search(r"<body>(.*)</body>", html, re.S)
    body = m.group(1) if m else html
    batch = args.batch or find_latest_batch()
    title = parse_title(batch) or "十二星座壁纸"
    out = os.path.join(OUT_DIR, "mock%s.html" % tag)
    n = body.count("<img")
    rows = (n + args.cols - 1) // args.cols
    tail_n = len(resolve_tail(args))
    with open(out, "w", encoding="utf-8") as f:
        f.write(MOCK_TMPL % (MOCK_CSS, title, body, rows, args.cols, n, tail_n))
    print("MOCK=%s  (%d 行 × %d 列, %d 张)" % (out, rows, args.cols, n))


# ────────────────────────── 粘贴链路 ──────────────────────────
def _eprint(*a):
    print(*a, flush=True)


def resolve_tail(args):
    """--tail 取值：none=完全无字 / default=内置两行 / 自定义=用 | 分隔的多行。"""
    v = (getattr(args, "tail", None) or "default").strip()
    if v.lower() in ("none", "off", "no", "0"):
        return []
    if v.lower() in ("default", "on", "1", ""):
        return list(DEFAULT_TAIL)
    return [x.strip() for x in v.split("|") if x.strip()]


def find_editor(browser, reuse=None):
    """reuse 传 appmsgid 时，只认那一篇草稿的编辑页（用于「原地重贴补一句尾部」）。

    不传 reuse 时走下面 isNew=1 的逻辑（新建草稿的正常路径）。
    """
    if reuse:
        for ctx in browser.contexts:
            for pg in ctx.pages:
                if ("appmsgid=%s" % reuse) in (pg.url or ""):
                    return pg
        raise SystemExit(
            "--reuse %s：没找到该草稿的编辑页。请先在浏览器打开：\n"
            "  https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&action=edit"
            "&type=77&appmsgid=%s&token=<token>&lang=zh_CN" % (reuse, reuse))
    """🔴 2026-11-02 修：优先取「空白新建页」(isNew=1)，绝不误取已保存草稿页。

    事故：B4 存好草稿后，B5 的 open_editor 新开了空白页，但本函数按 ctx.pages 顺序
    返回了**第一个** appmsg_edit —— 那是 B4 的已保存草稿页（带 appmsgid）。
    于是 B5 的清空正文 + 粘贴 + 改标题全部作用在 B4 草稿上，把 B4 就地改写成 B5。
    """
    cands = []
    for ctx in browser.contexts:
        for pg in ctx.pages:
            u = pg.url or ""
            if "appmsg_edit" in u:
                cands.append((pg, u))
    if not cands:
        return None
    for pg, u in cands:
        if "isNew=1" in u:
            return pg
    # 只剩已保存草稿页 → 明确报错，避免覆盖上一篇
    raise SystemExit(
        "REFUSE_OVERWRITE：当前只有已保存草稿页（appmsgid），没有空白新建页。\n"
        "  直接粘贴会覆盖那篇草稿。请先 open_editor.py 新开空白页，"
        "或关掉旧草稿页后再跑。\n  命中页面: %s" % cands[0][1][:120])


def body_qpic_srcs(page):
    return page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        const pm = pms[pms.length-1];
        return [...pm.querySelectorAll('img')].map(im => im.src || '').filter(s => s.includes('qpic.cn'));
    }""")


def dismiss_overlays(page):
    """公众号编辑器 5 个系统弹层会拦截指针事件，用 class + 样式离线掉（新弹层不受影响）。"""
    try:
        page.evaluate("""() => {
            const sel = '.weui-desktop-dialog__wrp, .weui-desktop-mask, .weui-desktop-dialog';
            document.querySelectorAll(sel).forEach(el => el.classList.add('stray-hide'));
            if (!document.getElementById('stray-hide-style')) {
                const st = document.createElement('style');
                st.id = 'stray-hide-style';
                st.textContent = '.stray-hide{display:none !important;pointer-events:none !important;}';
                document.head.appendChild(st);
            }
        }""")
    except Exception:
        pass


def wait_new_image(page, before, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        cur = set(body_qpic_srcs(page))
        new = cur - before
        if new:
            return list(new)[0]
        page.wait_for_timeout(1200)
    return None


# ── 内容指纹 → qpic 地址缓存（素材库删不掉，所以同图只准传一次）──
CACHE_FILE = os.path.join(OUT_DIR, "qpic_cache.json")


def md5_of(path, chunk=1 << 20):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_cache(c):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=1)


def upload_one(page, img, tries=3, wait=45):
    """上传单张，等到出现新的 qpic 地址；偶发超时（实测会卡在空白占位）靠重试兜住。"""
    for t in range(1, tries + 1):
        before = set(body_qpic_srcs(page))
        try:
            page.locator("input[type=file]").first.set_input_files(img, timeout=30000)
        except Exception as e:
            _eprint("    set_input_files 异常：%s（先等确认，异常≠失败）" % str(e)[:60])
        got = wait_new_image(page, before, timeout=wait)
        if got:
            return got
        _eprint("    第 %d/%d 次未确认 → %s" % (t, tries, "重试" if t < tries else "放弃"))
        page.wait_for_timeout(2500)
    return None


def cmd_paste(args):
    from playwright.sync_api import sync_playwright

    batch = args.batch or find_latest_batch()
    imgs = pick_images(batch, args.start, args.count, args.prefix)
    if len(imgs) != args.count:
        raise SystemExit("需要 %d 张，实际取到 %d 张" % (args.count, len(imgs)))

    # 同题重发闸门（2026-11-06 数据复盘后加）：碰编辑器之前就拦，不产生素材库污染。
    _override = (getattr(args, "title", None) or "").strip() or None
    if os.environ.get("WB_ALLOW_DUP_TITLE") != "1":
        try:
            import title_guard as _tg
            if _override:
                # 拆期第二篇（--title）：用覆盖标题去比对历史
                import datetime as _dt
                _today = _dt.date.today()
                _blocks, _warns = [], []
                for _d, _t, _n in _tg.scan_history(exclude_dir=batch):
                    _gap = (_today - _d).days
                    if 0 <= _gap <= 7:
                        _lv, _wy = _tg.judge(_override, _t)
                        if _lv == "block":
                            _blocks.append((_d, _t, _n, _wy))
                        elif _lv == "warn":
                            _warns.append((_d, _t, _n, _wy))
                _lvl = "block" if _blocks else ("warn" if _warns else "ok")
                _ttl = _override
            else:
                _lvl, _ttl, _blocks, _warns = _tg.check_batch(batch, days=7)
            for _d, _t, _n, _why in _warns:
                _eprint("[guard] 同系列 %s：%s（%s）" % (_d, _t[:32], _why[:30]))
            if _lvl == "block":
                for _d, _t, _n, _why in _blocks:
                    _eprint("[guard] ✗ 同题 %s：%s → %s" % (_d, _t[:36], _why[:34]))
                raise SystemExit("TITLE_DUPLICATE（近 7 天已发过同母题：%s）"
                                 % _blocks[0][1][:40])
            if _lvl == "ok":
                _eprint("[guard] ✅ 同题查重通过：%s" % _ttl[:40])
        except SystemExit:
            raise
        except Exception as _e:
            _eprint("[guard] 查重模块异常（%s）→ 放行" % str(_e)[:50])

    _eprint("[init] 批次 %s  取第 %d~%d 张（前缀 %s）"
            % (batch, args.start, args.start + len(imgs) - 1, args.prefix))

    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP, timeout=120000)
    page = find_editor(browser, reuse=getattr(args, "reuse", None))
    if not page:
        p.stop()
        raise SystemExit("NO_MP_EDIT（请先打开一个空的公众号图文编辑页）")
    page.bring_to_front()
    page.wait_for_timeout(1200)

    title = _override or parse_title(batch) or "十二星座壁纸"

    # ── 1. 清空正文 ──
    for _ in range(4):
        page.evaluate("""() => {
            const pms = document.querySelectorAll('div.ProseMirror');
            const pm = pms[pms.length-1]; pm.focus();
            const r = document.createRange(); r.selectNodeContents(pm);
            const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
        }""")
        page.keyboard.press("Delete")
        page.wait_for_timeout(200)
        page.keyboard.press("Control+a")
        page.wait_for_timeout(120)
        page.keyboard.press("Backspace")
        page.wait_for_timeout(350)
        st = page.evaluate("""() => {
            const pms=document.querySelectorAll('div.ProseMirror'); const pm=pms[pms.length-1];
            return {imgs: pm.querySelectorAll('img').length, txt: (pm.innerText||'').trim().length};
        }""")
        if st["imgs"] == 0 and st["txt"] == 0:
            break
    _eprint("[1] 清空后 %s" % st)

    # ── 2. 逐张上传（串行，规避微信批量竞态）→ 收 qpic；带重试 + 内容指纹幂等 ──
    dismiss_overlays(page)
    page.evaluate("""() => {
        for (const el of document.querySelectorAll('button,[role=button],div,span')) {
            if ((el.textContent||'').trim() === '图片' && el.offsetParent !== null) { el.click(); return; }
        }
    }""")
    page.wait_for_timeout(900)

    cache = load_cache()
    qpics = []
    for i, img in enumerate(imgs, 1):
        name = os.path.basename(img)
        h = md5_of(img)
        if h in cache:
            qpics.append(cache[h])
            _eprint("[2] %d/%d  %s  ← 缓存命中，跳过上传" % (i, len(imgs), name))
            continue
        got = upload_one(page, img, tries=3, wait=45)
        if not got:
            save_cache(cache)
            p.stop()
            raise SystemExit("[2] #%02d %s 三次重试仍失败，中止（已成功的已写入缓存，重跑不会重复上传）"
                             % (i, name))
        cache[h] = got
        save_cache(cache)
        qpics.append(got)
        _eprint("[2] %d/%d  %s" % (i, len(imgs), name))
    page.wait_for_timeout(4000)

    # ── 3. 用 qpic 地址重建 N 宫格，写成本地页 ──
    os.makedirs(OUT_DIR, exist_ok=True)
    tag = "_" + args.tag if getattr(args, "tag", "") else ""
    frag = os.path.join(OUT_DIR, "fragment%s.html" % tag)
    with open(frag, "w", encoding="utf-8") as f:
        f.write(PAGE_TMPL % ("fragment", build_grid_html(qpics, args.cols, tail=resolve_tail(args))))
    _eprint("[3] 宫格 HTML 已生成（%d 图 × 每行 %d）" % (len(qpics), args.cols))

    # ── 4. 清空（保留素材，不重新上传）→ 打开 fragment → 真实 Ctrl+A/C → Ctrl+V ──
    for _ in range(3):
        page.evaluate("""() => {
            const pms = document.querySelectorAll('div.ProseMirror');
            const pm = pms[pms.length-1]; pm.focus();
            const r = document.createRange(); r.selectNodeContents(pm);
            const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
        }""")
        page.keyboard.press("Delete")
        page.wait_for_timeout(200)
    page.wait_for_timeout(500)

    src_tab = browser.contexts[0].new_page()
    # 只等 DOM（Ctrl+A/C 复制的是 DOM 结构，不需要等 12 张远程图 load 完；
    # 等 load 会因图多而 30s 超时，实测踩过）
    src_tab.goto("file:///" + frag.replace("\\", "/"),
                 wait_until="domcontentloaded", timeout=60000)
    try:
        # CDP 接管的是真实窗口，viewport 由窗口决定，设置失败不影响复制
        src_tab.set_viewport_size({"width": 420, "height": 900})
    except Exception:
        pass
    src_tab.wait_for_timeout(1500)
    src_tab.click("body", position={"x": 10, "y": 10})
    src_tab.keyboard.press("Control+a")
    src_tab.wait_for_timeout(250)
    src_tab.keyboard.press("Control+c")   # 真实复制 → 剪贴板里是 CF_HTML 富文本
    src_tab.wait_for_timeout(600)
    _eprint("[4] 已复制宫格 HTML 到剪贴板")

    page.bring_to_front()
    page.wait_for_timeout(600)
    page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        const pm = pms[pms.length-1]; pm.focus();
        const r = document.createRange(); r.selectNodeContents(pm); r.collapse(true);
        const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
    }""")
    page.wait_for_timeout(300)
    page.keyboard.press("Control+v")
    page.wait_for_timeout(5000)
    try:
        src_tab.close()
    except Exception:
        pass

    # ── 5. 保存前硬校验：图数 / 每行张数 / 无夹图文字 / 比例 / 正文高度 ──
    stat = page.evaluate(("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        const pm = pms[pms.length-1];
        const imgs = [...pm.querySelectorAll('img')].filter(im => (im.src||'').includes('qpic.cn'));
        // ⚠️ 微信在每个图片格内会多塞一个 0 宽的 ProseMirror 占位 <img>（src 为空），
        //    统计「每行几张」必须只数 qpic 图，否则 3 张/行会被数成 6 张。
        const qn = el => [...el.querySelectorAll('img')].filter(i => (i.src||'').includes('qpic.cn')).length;
        const isFlex = el => el && getComputedStyle(el).display === 'flex';
        const rows = [...pm.querySelectorAll('section')]
            .filter(s => isFlex(s) && qn(s) > 0)
            .filter(s => {           // 只保留最外层 flex 行，避免嵌套重复计数
                let a = s.parentElement;
                while (a && a !== pm) { if (a.tagName === 'SECTION' && isFlex(a)) return false; a = a.parentElement; }
                return true;
            })
            .map(qn);
        // 正文实际高度：优先取外层 grid section；微信有时会把外层拆掉（各行变同级），
        // 那就退回「所有顶层子节点高度之和」。
        const outer = [...pm.querySelectorAll('section')].find(s => (s.getAttribute('style')||'').includes('width:__GRIDW__px'));
        const sumH = [...pm.children].reduce((a, c) => a + Math.round(c.getBoundingClientRect().height), 0);
        return {
            imgs: imgs.length,
            uniq: new Set(imgs.map(i => (i.src||'').split('?')[0])).size,
            txt: (pm.innerText||'').trim().length,
            txtHead: (pm.innerText||'').trim().slice(0, 60),
            rows: rows,
            ratios: imgs.map(i => +(i.naturalWidth / i.naturalHeight).toFixed(3)).filter(r => r),
            gridH: outer ? Math.round(outer.getBoundingClientRect().height) : sumH
        };
    }""").replace("__GRIDW__", str(GRID_W)))
    expect_rows = [args.cols] * (len(imgs) // args.cols)
    if len(imgs) % args.cols:
        expect_rows.append(len(imgs) % args.cols)
    tail_txt = "".join(resolve_tail(args))
    problems = []
    if stat["imgs"] != len(imgs):
        problems.append("正文图数 %d≠%d" % (stat["imgs"], len(imgs)))
    if stat["uniq"] != len(imgs):
        problems.append("独立图 %d≠%d（有重复上传）" % (stat["uniq"], len(imgs)))
    if stat["rows"] != expect_rows:
        problems.append("每行张数 %s ≠ 期望 %s（flex 被洗掉？）" % (stat["rows"], expect_rows))
    if stat["txt"] > len(tail_txt) + 8:
        problems.append("正文夹了多余文字 %d 字：%s…" % (stat["txt"], stat["txtHead"]))
    bad_ratio = [r for r in stat["ratios"] if not (0.30 <= r <= 0.65)]
    # 2026-11-27 加：IP 日历壁纸是 16:9 电脑横版（ratio≈1.78），属合法输入。
    # 只有「全部越界图都在横版区间」才放行；真混排（竖版+三连图等）仍然照拦。
    if bad_ratio and all(1.55 <= r <= 2.05 for r in bad_ratio):
        bad_ratio = []
    if bad_ratio:
        problems.append("非竖幅壁纸混入：ratio=%s" % bad_ratio[:4])

    _eprint("[5] 图数=%d 独立=%d 每行=%s 文字=%d 字 正文高=%dpx ≈ %.2f 屏 比例=%s"
            % (stat["imgs"], stat["uniq"], stat["rows"], stat["txt"],
               stat["gridH"], stat["gridH"] / 800.0, sorted(set(stat["ratios"]))[:3]))
    audit = {"batch": batch, "n": len(imgs), "cols": args.cols, "tail": resolve_tail(args),
             "stat": stat, "problems": problems, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    # 留档写到模板目录（批次文件夹按规范只放 12 张壁纸+参考图+文案+封面，不放调试产物）
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, "_grid_verify_%s.json" % os.path.basename(batch)),
                  "w", encoding="utf-8") as f:
            json.dump(audit, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    if problems:
        _eprint("[!] 校验未通过 → 未保存：")
        for x in problems:
            _eprint("      - " + x)
        page.wait_for_timeout(800)
        p.stop()
        raise SystemExit(3)

    # ── 6. 标题 + 作者 ──
    dismiss_overlays(page)
    try:
        page.locator('.js_title_main').first.click()
        page.wait_for_timeout(400)
        page.keyboard.press("Control+a")
        page.keyboard.type(title, delay=20)
        _eprint("[6] 标题: %s" % title[:30])
    except Exception as e:
        _eprint("[6] 标题失败 %s" % str(e)[:60])
    try:
        page.locator("#author").evaluate("el => el.focus()")
        page.keyboard.press("Control+a")
        page.keyboard.type("关注👉", delay=15)
    except Exception as e:
        _eprint("[6] 作者跳过 %s" % str(e)[:60])

    # ── 7. 存草稿 ──
    if args.no_save:
        _eprint("[7] --no-save，不保存")
        p.stop()
        return
    saved = False
    for t in ["保存为草稿", "保存草稿", "存草稿箱"]:
        loc = page.locator("text=%s" % t)
        if loc.count() > 0:
            try:
                loc.first.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                loc.first.click(timeout=6000)
                saved = True
                _eprint("[7] 已保存: %s" % t)
                break
            except Exception:
                pass
    if not saved:
        _eprint("[7] 保存失败 → 请人工点「保存为草稿」")
    page.wait_for_timeout(2500)
    p.stop()


def parse_title(batch):
    """取本批标题（用于正文 title 与编辑器输入）。

    2026-11-06 起统一走 title_guard.parse_title —— 带脏行过滤。
    老逻辑「取第一个非 # 行」会把 `> **状态：已重构`、`（GPT 限速未返回，用拟定版）`
    这类说明行当成标题发出去（历史批次里确实存在）。
    """
    try:
        import title_guard
        return title_guard.parse_title(batch)
    except Exception:
        pass
    files = glob.glob(os.path.join(batch, "标题_*.md"))
    if not files:
        return None
    dated = [f for f in files if re.search(r"20\d{2}", os.path.basename(f))]
    files = sorted(dated) if dated else sorted(files)
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            for line in f:
                s = line.strip().strip("*").strip()
                if not s or s.startswith("#"):
                    continue
                if s[0] in ">-+*|`" or (s[0] in "（(" and s[-1] in "）)"):
                    continue
                if re.search(r"[\u4e00-\u9fff]", s) and len(s) >= 6:
                    return s
    return None


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--batch", default=None)
        p.add_argument("--start", type=int, default=1, help="从第几张开始（1-based，默认 1）")
        p.add_argument("--count", type=int, default=12,
                       help="取几张（默认 12 = 一批全放；拆期发布时才改成 6）")
        p.add_argument("--cols", type=int, default=3, help="每行几张（默认 3 → 4 行 3 列）")
        p.add_argument("--prefix", default="zodiac")
        p.add_argument("--tag", default="", help="输出文件名后缀，如 4x3 → fragment_4x3.html")
        p.add_argument("--tail", default="default",
                       help="文末极短文字：default=内置两行 / none=完全无字 / 自定义用 | 分行")
        p.add_argument("--reuse", default=None,
                       help="原地重贴指定 appmsgid 的草稿（补尾部用），不新开页、不产生重复草稿")

    common(sub.add_parser("render"))
    common(sub.add_parser("mock"))
    pp = sub.add_parser("paste")
    common(pp)
    pp.add_argument("--no-save", action="store_true")
    pp.add_argument("--allow-dup-title", action="store_true",
                    help="放行「同题重发」闸门（默认近 7 天同母题直接 TITLE_DUPLICATE 退出）")
    pp.add_argument("--title", default=None,
                    help="覆盖标题（拆期第二篇用：如 --start 7 --count 6 --title \"...\"）；仍走同题查重")

    args = ap.parse_args()
    if getattr(args, "allow_dup_title", False):
        os.environ["WB_ALLOW_DUP_TITLE"] = "1"
    if args.cmd == "render":
        cmd_render(args)
    elif args.cmd == "mock":
        cmd_mock(args)
    elif args.cmd == "paste":
        cmd_paste(args)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
