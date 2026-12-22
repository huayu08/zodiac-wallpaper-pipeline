"""中文批次路径安全包装器（坑⑲）：

Windows 下 Git Bash 把中文路径经 argv 传给 Python 会编码损坏，
导致脚本静默拿到错路径。本包装器在 Python 内部自行设置 sys.argv，
再用 runpy 执行目标脚本，规避 argv 编码问题。

用法：
  python _run_batch.py <目标脚本名> <批次文件夹绝对路径> [其他参数...]
示例：
  python _run_batch.py rebuild_draft_body.py "F:/WorkBuddyAssets/12星座壁纸/2026-09-15_血蔷薇王座"
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    if len(sys.argv) < 3:
        print("usage: python _run_batch.py <script.py> <batch_dir> [args...]")
        sys.exit(2)
    script, batch = sys.argv[1], sys.argv[2]
    rest = sys.argv[3:]
    target = script if os.path.isabs(script) else os.path.join(HERE, script)
    sys.argv = [target, "--batch", batch] + rest
    print(f"[_run_batch] argv={sys.argv[1:]}", flush=True)
    runpy.run_path(target, run_name="__main__")


if __name__ == "__main__":
    main()
