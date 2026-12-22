# -*- coding: utf-8 -*-
"""草稿收尾一条龙：设封面 → 声明原创（2026-11-02 起的唯一收尾入口）。

用法：
    python finalize_draft.py <appmsgid> "<编号>_<选题名>_封面"

例：
    python finalize_draft.py 100014276 "B5_新兰樱花季_封面"

说明：
  - 与老 `finish_draft.py`（12 星座壁纸线，封面一律人工）不是同一套，别混用。
  - 两件事都只在草稿内生效、不对外发布；**不含任何「发表 / 群发」动作**。
  - 封面名必须带批次前缀（图片库保留原文件名，全叫 wechat_cover.png 会互相覆盖）。
  - 两者都幂等：封面已设、原创已声明时会各自打印 ALREADY 并跳过。
  - 全成功后打印 RESULT DRAFT_FINISHED_OK。
"""
import os
import sys
import subprocess

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(script, args):
    print("=" * 64, flush=True)
    print(">> %s %s" % (script, " ".join(args)), flush=True)
    return subprocess.run([PY, os.path.join(SCRIPTS, script)] + args).returncode


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    aid, cover = sys.argv[1].strip(), sys.argv[2].strip()

    rc = run("set_cover.py", [aid, cover])
    if rc != 0:
        raise SystemExit("COVER_FAILED：封面未设成功，已停在这里（原创未执行）")

    rc = run("set_original.py", [aid])
    if rc != 0:
        raise SystemExit("ORIGINAL_FAILED：封面已设好，原创未成功，需人工确认")

    print("=" * 64, flush=True)
    print("RESULT DRAFT_FINISHED_OK", flush=True)


if __name__ == "__main__":
    main()
