# -*- coding: utf-8 -*-
"""诊断 composer 可见性/发送按钮（只读）。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright

KEY = sys.argv[1]
JS = r"""
() => {
  const out = {url: location.href, scrollY: window.scrollY, ih: window.innerHeight};
  out.composers = [...document.querySelectorAll('form .ProseMirror, div#prompt-textarea')].map(n => {
    const r = n.getBoundingClientRect();
    const cs = getComputedStyle(n);
    return {cls: n.className.slice(0,40), vis: cs.visibility, disp: cs.display,
            op: cs.opacity, rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
            editable: n.getAttribute('contenteditable'), text: (n.innerText||'').slice(0,40)};
  });
  out.buttons = [...document.querySelectorAll('form button')].map(n => {
    const r = n.getBoundingClientRect();
    return {label: (n.getAttribute('aria-label')||'').slice(0,20), dis: n.disabled,
            rect: [Math.round(r.x), Math.round(r.y)]};
  });
  const f = document.querySelector('form');
  if (f) { const r = f.getBoundingClientRect();
    out.form = [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; }
  return out;
}
"""

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
    for ctx in b.contexts:
        for p in ctx.pages:
            if KEY in p.url:
                print(p.url)
                d = p.evaluate(JS)
                for k, v in d.items():
                    print(k, "=", v)
                sys.exit(0)
print("NOT FOUND")
