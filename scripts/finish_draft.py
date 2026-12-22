# ⛔ 已作废（2026-11-02）——请改用 finalize_draft.py
#
# 本脚本是 12 星座壁纸线的旧收尾（原创声明 + 可选封面），前提是「封面弹层无法自动化、一律转人工」。
# 该前提已于 2026-11-02 被推翻，现在一条命令做完封面 + 原创（幂等）：
#   python upload_to_material.py "<批次>/封面/wechat_cover.png" --as "<批次名>_封面.png"
#   python finalize_draft.py <appmsgid> "<批次名>_封面"
# auto_gen.py 的阶段6 已自动调这两步，日常不用手工跑。本文件仅留档，勿再使用。
# ---------------------------------------------------------------------------
"""Step 7 收尾：原创声明（默认）+ 可选封面设置 + 重新保存草稿。

🔴 设计红线（2026-09-18 修订，坑㉙）：
  - **默认不碰封面**。封面弹层无法稳定自动化，且当年探索式点击封面区**导致文章被误发表**。
    封面一律转人工（文件已在 `封面/wechat_cover.png`，人工 1 分钟搞定）。
    确实想试自动化时显式加 `--with-cover`。
  - 全程真实点击，**不用 DOM 注入**（`evaluate(()=>el.click())` 会被风控识别为机器人）。
  - 任何一步找不到元素即安全停下（草稿已存，不破坏）。

用法：
   python finish_draft.py                 # 只做原创声明 + 重新保存（推荐）
   python finish_draft.py --with-cover    # 额外尝试自动设封面（有风险，慎用）
"""
import os, glob, argparse, sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
ASSETS_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"


def find_editor(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "appmsg_edit" in pg.url:
                return pg
    return None


def latest_batch():
    dirs = [d for d in glob.glob(os.path.join(ASSETS_ROOT, "*"))
            if os.path.isdir(d) and not os.path.basename(d).startswith("_")]
    return max(dirs, key=os.path.getmtime) if dirs else None


def dismiss_overlays(page):
    """清掉会拦截点击的弹层：真实 Esc + CSS 隐藏。绝不点击弹层里的按钮。"""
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
            print("[overlay] 隐藏了 %d 个拦截弹层（未点击任何按钮）" % n, flush=True)
    except Exception as e:
        print("[overlay] 清理异常: %s" % e)


def save_draft(page):
    """真实点击「保存为草稿」；不用 DOM 注入兜底（核心规则 #7）。"""
    for t in ["保存为草稿", "保存草稿", "存草稿箱"]:
        btn = page.locator("text=%s" % t)
        if btn.count() > 0:
            try:
                btn.first.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                btn.first.click(timeout=6000)
                print("[C] 保存: %s" % t)
                return True
            except Exception as e:
                print("[C] 保存失败 %s: %s" % (t, e))
    for sel in ['button:has-text("保存为草稿")', 'a:has-text("保存为草稿")',
                'button:has-text("保存")', 'a:has-text("保存")']:
        loc = page.locator(sel).first
        if loc.count():
            try:
                loc.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                loc.click(timeout=8000)
                print("[C] 保存(真实点击重试): %s" % sel)
                return True
            except Exception as e:
                print("[C] 保存重试失败 %s: %s" % (sel, e))
    print("[C] ❌ 保存失败：请人手动点「保存为草稿」（AI 不做 DOM 注入点击）")
    return False


def declare_original(page):
    """原创声明：入口「未声明」(.js_unset_original_title) → 勾协议 → 确定。全真实点击。"""
    print("[B] 原创声明")
    dismiss_overlays(page)
    entry = page.locator('.js_unset_original_title').first
    if entry.count() == 0:
        print("[B] 无「未声明」入口（可能已声明），跳过")
        return True
    try:
        entry.click(timeout=8000)
        page.wait_for_timeout(2500)
    except Exception as e:
        print("[B] 原创声明入口点击失败，转交人工: %s" % e)
        return False

    agreed = False
    for sel in ['.weui-desktop-dialog__ft label', 'text=我已阅读并同意',
                'input[type=checkbox]:visible']:
        loc = page.locator(sel)
        if loc.count():
            try:
                loc.first.click(timeout=4000)
                page.wait_for_timeout(600)
                agreed = True
                break
            except Exception:
                continue
    if not agreed:
        box = page.locator('.weui-desktop-dialog__ft').first.bounding_box()
        if box:
            page.mouse.click(box["x"] + 12, box["y"] + 15)
            page.wait_for_timeout(600)
            agreed = True

    ok = False
    for t in ["确定", "确认"]:
        btn = page.locator('button:visible:has-text("%s")' % t)
        if btn.count():
            try:
                btn.first.click(timeout=6000)
                page.wait_for_timeout(3500)
                ok = True
                break
            except Exception:
                continue
    left = page.locator('.js_unset_original_title').count()
    done = ok and left == 0
    print("[B] 原创声明%s" % ("完成 ✅" if done else "未完成 → 请人手动兜底"))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default=None)
    ap.add_argument("--with-cover", action="store_true",
                    help="额外尝试自动设封面（有误发表风险，慎用；默认不做）")
    args = ap.parse_args()
    batch = args.batch or latest_batch()
    if not batch:
        print("NO_BATCH"); sys.exit(2)
    cover = os.path.join(batch, "封面", "wechat_cover.png")
    print("批次: %s" % batch)

    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP, timeout=120000)
    page = find_editor(browser)
    if not page:
        print("NO_EDITOR：没有打开的公众号编辑器页（先跑 open_editor.py）")
        p.stop(); sys.exit(2)
    page.bring_to_front()
    page.wait_for_timeout(1200)

    if args.with_cover:
        print("[A] ⚠️ 已要求自动设封面，但该流程实测不稳定且曾导致误发表 —— "
              "本版不实现，仍请人工在编辑器页完成。文件：%s" % cover)
    else:
        print("[A] 跳过封面设置（转人工）。文件：%s" % cover)

    declare_original(page)

    dismiss_overlays(page)
    save_draft(page)
    page.wait_for_timeout(3000)
    print("FINISH_DONE")
    p.stop()


if __name__ == "__main__":
    main()
