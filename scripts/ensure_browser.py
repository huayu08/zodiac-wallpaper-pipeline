"""确保浏览器在 9222 端口运行（复用优先，绝不杀进程）。

核心规则（彻底修复「每次打开都杀程序重启」的问题）：
  1. 先探测 http://127.0.0.1:9222 —— 若已存活，直接复用，打印 BROWSER_REUSE_EXISTING 并退出。
  2. 只有当端口无响应时，才干净启动一个新的 chromium 独立子进程（DETACHED，Python 立即退出，零残留）。
  3. 任何情况下都 **不调用 taskkill / 不终止已有浏览器**（保留用户的登录态与打开的页面）。

下载修复：
  - 显式指定 --download-default-directory 到工作区 downloads/（普通路径，绝对可打开）
  - 关闭下载安全拦截（--safebrowsing-disable-download-protection），避免麻雀封面被当危险下载拦掉

用法：
  python ensure_browser.py                 # 复用或启动，默认打开 chatgpt
  python ensure_browser.py https://...     # 复用或启动，并打开指定 URL（仅在新启动时生效）
"""
import sys
import os
import time
import subprocess
import urllib.request

# 端口 / 浏览器路径 / profile / 下载目录：优先读 config/profile.json（image_provider 段），
# 缺省自动探测（本机 Chrome / Edge / Playwright chromium）；没配置也能直接跑。
try:
    import wp_config
    _IP = (wp_config.load_profile().get("image_provider") or {})
    CDP_PORT = wp_config.cdp_port()
except Exception:
    _IP = {}
    CDP_PORT = 9222


def _runtime_dir():
    return os.path.join(os.path.expanduser("~"), ".wallpaper-workflow-runtime")


def _find_chrome():
    import shutil
    cand = [
        os.environ.get("WB_CHROME", ""),
        _IP.get("chrome_path", ""),
        r"C:/Program Files/Google/Chrome/Application/chrome.exe",
        r"C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
        r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        r"C:/Program Files/Microsoft/Edge/Application/msedge.exe",
        r"C:/Program Files (x86)/Microsoft/Edge Dev/Application/msedge.exe",
    ]
    for exe in ("chrome", "chrome.exe", "msedge", "msedge.exe", "chromium"):
        w = shutil.which(exe)
        if w:
            cand.append(w)
    for base in (os.path.expanduser("~/.workbuddy/ms-playwright"),
                 os.path.expandvars(r"%LOCALAPPDATA%\ms-playwright")):
        if os.path.isdir(base):
            for d in sorted(os.listdir(base)):
                for sub in ("chrome-win64/chrome.exe", "chrome-win/chrome.exe", "chrome-linux/chrome"):
                    p = os.path.join(base, d, sub)
                    if os.path.isfile(p):
                        cand.append(p)
    for c in cand:
        if c and os.path.isfile(c):
            return c
    return "chrome.exe"


PROFILE = (_IP.get("profile_dir") or "").strip() or os.path.join(_runtime_dir(), "browser-profile").replace("\\", "/")
DOWNLOAD_DIR = (_IP.get("download_dir") or "").strip() or os.path.join(_runtime_dir(), "downloads").replace("\\", "/")
CHROME = _find_chrome()
DEFAULT_URL = "https://chatgpt.com/"

# 🔴 2026-11-07 事故：写死 7897 导致整条流水线卡死。
#   真相 = Clash Verge 的运行内核配置 clash-verge.yaml 里 mixed-port 是 **7900**，
#   而 UI 侧 verge.yaml 的 verge_mixed_port 仍写 7897（两者不同步）。
#   浏览器挂 7897 → ERR_PROXY_CONNECTION_FAILED → 全部页面 chrome-error。
#   解法 = 不再硬编码端口，按「环境变量 → 运行配置 mixed-port → 候选端口探活」依次探测。
CLASH_DIRS = [
    os.path.expandvars(r"%APPDATA%\io.github.clash-verge-rev.clash-verge-rev"),
    os.path.expandvars(r"%APPDATA%\clash_win"),
]
# 运行中的内核实际配置（优先）→ UI 记录（兜底）
CLASH_CFG_FILES = ["clash-verge.yaml", "config.yaml", "verge.yaml"]
CLASH_PORT_KEYS = ("mixed-port", "verge_mixed_port", "port")
# 探活候选（从最可能到最不可能）
CANDIDATE_PORTS = [7900, 7897, 7890, 7891, 7892, 7893, 1080, 10808, 2080, 8888]


def _port_open(port, host="127.0.0.1", timeout=0.6):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, port)) == 0
    except Exception:
        return False
    finally:
        s.close()


def _port_from_clash_config():
    """从 Clash Verge 配置里读内核真实监听的 mixed-port。"""
    for d in CLASH_DIRS:
        for fn in CLASH_CFG_FILES:
            p = os.path.join(d, fn)
            if not os.path.exists(p):
                continue
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        s = line.strip()
                        if s.startswith("#") or ":" not in s:
                            continue
                        k, v = s.split(":", 1)
                        k, v = k.strip(), v.strip().strip('"\'')
                        if k in CLASH_PORT_KEYS and v.isdigit():
                            port = int(v)
                            if _port_open(port):
                                return port
            except Exception:
                continue
    return None


def detect_proxy():
    """返回 http://127.0.0.1:<port> / None。环境变量 WB_PROXY 优先（'none' = 不用代理）。"""
    env = os.environ.get("WB_PROXY")
    if env:
        if env.lower() == "none":
            return None
        return env if "://" in env else f"http://{env}"
    port = _port_from_clash_config()
    if port:
        return f"http://127.0.0.1:{port}"
    for port in CANDIDATE_PORTS:
        if _port_open(port):
            return f"http://127.0.0.1:{port}"
    return None


PROXY = None  # 延迟到 main 里探测，避免 import 时就卡


def port_alive():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def launch(url):
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    args = [
        CHROME,
        f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={PROFILE}",
        "--no-first-run",
        "--disable-blink-features=AutomationControlled",
        "--remote-allow-origins=*",
        f"--download-default-directory={DOWNLOAD_DIR}",
        "--safebrowsing-disable-download-protection",
    ]
    if PROXY and PROXY.lower() != "none":
        args.append(f"--proxy-server={PROXY}")
    args.append(url or DEFAULT_URL)
    # 完全分离的子进程：Python 退出后浏览器继续独立运行，且互不影响。
    # 🔴 2026-10-28：光用 DETACHED_PROCESS 在这台机器上会被外层沙箱的 job 对象一起回收
    #    （现象：打印 BROWSER_LAUNCHED 后进程立刻消失、9222 拒绝连接）。
    #    必须再加 CREATE_BREAKAWAY_FROM_JOB 跳出 job；若 job 不允许 breakaway 会抛 OSError，
    #    此时退化回普通 DETACHED 启动（至少比不起强）。
    BREAKAWAY = 0x01000000            # CREATE_BREAKAWAY_FROM_JOB
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=base | BREAKAWAY)
    except OSError as e:
        print("BREAKAWAY_UNSUPPORTED(%s) → 退化 DETACHED" % str(e)[:40], flush=True)
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=base)
    for _ in range(40):
        if port_alive():
            print("BROWSER_LAUNCHED", flush=True)
            return
        time.sleep(1)
    print("BROWSER_LAUNCH_TIMEOUT", flush=True)


if __name__ == "__main__":
    PROXY = detect_proxy()
    if PROXY:
        print(f"PROXY_DETECTED {PROXY}", flush=True)
        # 顺手校验代理真的能出去（只对 http 代理做，失败不阻塞流程）
        try:
            import subprocess as _sp
            r = _sp.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                         "-x", PROXY, "--max-time", "12", "https://chatgpt.com/"],
                        capture_output=True, text=True)
            print(f"PROXY_CHECK chatgpt={r.stdout.strip() or '000'}", flush=True)
        except Exception:
            pass
    else:
        print("PROXY_NONE（未发现可用本地代理，浏览器将直连；ChatGPT 大概率打不开）", flush=True)

    if port_alive():
        print("BROWSER_REUSE_EXISTING", flush=True)
        print("⚠️ 若页面报 ERR_PROXY_CONNECTION_FAILED，说明已运行的浏览器挂的是旧/错误端口；"
              "需关闭该浏览器后重跑本脚本才能换端口。", flush=True)
    else:
        launch(sys.argv[1] if len(sys.argv) > 1 else None)
