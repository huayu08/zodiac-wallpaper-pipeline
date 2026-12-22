# -*- coding: utf-8 -*-
"""2026-09-28 只读探测：composer 真实 DOM（tag/class/contenteditable/祖先链）。"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
JS = r"""() => {
  const out = {};
  const pm = [...document.querySelectorAll('.ProseMirror')].map(e => {
    const chain = [];
    let n = e;
    for (let i = 0; i < 5 && n; i++) {
      chain.push(n.tagName + (n.id ? '#' + n.id : '') +
                 (n.className && typeof n.className === 'string' ? '.' + n.className.trim().split(/\s+/).join('.') : ''));
      n = n.parentElement;
    }
    return {ce: e.getAttribute('contenteditable'), chain: chain,
            ph: e.getAttribute('data-placeholder') || e.getAttribute('aria-label') || '',
            html: (e.outerHTML || '').slice(0, 160)};
  });
  out.pm = pm;
  out.ce = [...document.querySelectorAll('[contenteditable]')].map(e =>
      e.tagName + '|ce=' + e.getAttribute('contenteditable') +
      '|' + (typeof e.className === 'string' ? e.className.slice(0, 60) : ''));
  out.forms = [...document.querySelectorAll('form')].map(f => ({
      cls: (typeof f.className === 'string' ? f.className : '').slice(0, 80),
      pm: f.querySelectorAll('.ProseMirror').length,
      btns: [...f.querySelectorAll('button')].map(b => b.getAttribute('aria-label') || '')}));
  out.files = [...document.querySelectorAll('input[type=file]')].map(i => ({
      acc: i.accept, dis: i.disabled, cls: (typeof i.className === 'string' ? i.className : '').slice(0, 60)}));
  out.hasNewChatBtn = !!document.querySelector('[data-testid="create-new-chat-button"]');
  return out;
}"""

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(CDP)
    pages = []
    for ci, c in enumerate(b.contexts):
        for pg in c.pages:
            pages.append((ci, pg))
    for ci, pg in pages:
        u = pg.url or ""
        if "chatgpt.com" not in u:
            continue
        print("=" * 70)
        print("[ctx%d] %s" % (ci, u))
        try:
            d = pg.evaluate(JS)
        except Exception as e:
            print("  evaluate 失败: %s" % e)
            continue
        print("  ProseMirror 数:", len(d["pm"]))
        for m in d["pm"]:
            print("    ce=%s ph=%r" % (m["ce"], m["ph"]))
            print("    祖先链:", " < ".join(m["chain"]))
            print("    html:", m["html"])
        print("  contenteditable 元素:", d["ce"])
        print("  form 数:", len(d["forms"]))
        for f in d["forms"]:
            print("    form cls=%r pm=%d btns=%s" % (f["cls"], f["pm"], f["btns"]))
        print("  file inputs:", d["files"])
        print("  新聊天按钮存在:", d["hasNewChatBtn"])
