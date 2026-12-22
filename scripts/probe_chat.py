# -*- coding: utf-8 -*-
"""只读探测指定 ChatGPT 会话：消息列表 + 全部 estuary 图真实尺寸（不截图、不点击）。

用途（2026-09-24 新增，配合坑㊿之前的新坑）：
  auto_gen 计数卡在 N/6 不动 / 进程看似挂死时，先用本脚本看清 **ChatGPT 侧实际出了几张、什么比例**，
  再决定是补图、重开会话、还是重启流水线。绝不凭 auto_gen 的日志下结论。

用法：
  python probe_chat.py <会话URL子串>            # 例如 6ab4c3c9
  python probe_chat.py <会话URL子串> --state    # 额外打印生成状态（按钮 / 正文尾部文本）

⚠️ 参考图附件本身也带 estuary src，且常被算作「最后一条 user 之后」（1024x1536 r=0.67）。
   判定壁纸必须按真实比例 0.30~0.65 过滤，不要信 afterLastUser 单指标。
"""
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
WANT = sys.argv[1] if len(sys.argv) > 1 else ""
STATE = "--state" in sys.argv

JS = r"""
() => {
  const out = {url: location.href, msgs: [], imgs: []};
  document.querySelectorAll('[data-message-author-role]').forEach((n, i) => {
    out.msgs.push({i: i, role: n.getAttribute('data-message-author-role'),
                   text: (n.innerText || '').slice(0, 700).replace(/\n{2,}/g, ' | ')});
  });
  const seen = {};
  document.querySelectorAll('img').forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.includes('estuary')) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const id = m ? m[1] : s.slice(-20);
    if (seen[id]) { seen[id].n++; return; }
    seen[id] = {id: id, n: 1, w: im.naturalWidth, h: im.naturalHeight,
                c: im.complete, afterUser: 0};
    out.imgs.push(seen[id]);
  });
  const us = document.querySelectorAll('[data-message-author-role="user"]');
  const lastU = us.length ? us[us.length - 1] : null;
  if (lastU) {
    document.querySelectorAll('img').forEach(im => {
      const s = im.currentSrc || im.src || '';
      if (!s.includes('estuary')) return;
      if (lastU.compareDocumentPosition(im) & Node.DOCUMENT_POSITION_FOLLOWING) {
        const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
        if (m && seen[m[1]]) seen[m[1]].afterUser = 1;
      }
    });
  }
  const main = document.querySelector('main');
  const btns = [...document.querySelectorAll('button')].filter(b => b.offsetWidth || b.offsetHeight)
    .map(b => (b.getAttribute('data-testid') || '') + '|' + (b.getAttribute('aria-label') || ''))
    .filter(s => s.includes('|') && s.replace('|', ''));
  return Object.assign(out, {tail: main ? (main.innerText || '').slice(-900) : '', btns: btns});
}
"""

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(CDP)
    pg = None
    tabs = [t for c in b.contexts for t in c.pages if "chatgpt.com" in t.url]
    for t in tabs:
        if WANT and WANT in t.url:
            pg = t
            break
    if pg is None and not WANT and tabs:
        pg = tabs[0]
    if pg is None:
        print("TAB_NOT_FOUND (candidates: %s)" % ", ".join(t.url.split("/c/")[-1][:8] for t in tabs))
        raise SystemExit(1)
    print("PAGE:", pg.url)
    r = pg.evaluate(JS)
    print("MSGS:", len(r["msgs"]))
    for m in r["msgs"]:
        print("  [%d] %s: %s" % (m["i"], m["role"], m["text"][:400]))
    print("IMGS:", len(r["imgs"]))
    ok = 0
    for im in r["imgs"]:
        ratio = (im["w"] / im["h"]) if im["h"] else 0
        tag = "WALLPAPER" if 0.30 <= ratio <= 0.65 else ("COVER?" if ratio > 1.5 else "other")
        if tag == "WALLPAPER":
            ok += 1
        print("  id=%-16s %dx%d r=%.2f complete=%s afterLastUser=%d nodes=%d %s"
              % (im["id"][-14:], im["w"], im["h"], ratio, im["c"], im["afterUser"], im["n"], tag))
    print("合格竖图(WALLPAPER) =", ok)
    if STATE:
        print("BUTTONS:", " ; ".join(r["btns"][:40]))
        print("TAIL >>>")
        print(r["tail"])
