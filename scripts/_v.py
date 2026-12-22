# -*- coding: utf-8 -*-
"""批次路径常量 + 校验包装（坑⑲：中文路径不经 argv 传递）。"""
import runpy
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-16_黑蔷薇彩翼"


def run_script(name, extra):
    target = os.path.join(HERE, name)
    sys.argv = [target, "--batch", BATCH] + extra
    print("[_v] argv=%s" % sys.argv[1:], flush=True)
    runpy.run_path(target, run_name="__main__")


if __name__ == "__main__":
    # usage: python _v.py verify_generation.py --expect 6
    run_script(sys.argv[1], sys.argv[2:])
