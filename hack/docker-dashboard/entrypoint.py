#!/usr/bin/env python3
"""Small supervisor for mtproto-proxy plus the dashboard in one container."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


CONFIG_PATH = Path(os.getenv("MTPROTO_CONFIG_PATH", "/opt/mtproto-proxy/config.toml"))
PROXY_LOG_PATH = Path(os.getenv("MTPROTO_PROXY_LOG", "/var/log/mtproto-proxy/proxy.log"))
PROXY_PID_PATH = Path(os.getenv("MTPROTO_PROXY_PID", "/run/mtproto-proxy/proxy.pid"))
SUPERVISOR_PID_PATH = Path(
    os.getenv("MTPROTO_SUPERVISOR_PID", "/run/mtproto-proxy/supervisor.pid")
)
PROXY_BIN = os.getenv("MTPROTO_PROXY_BIN", "/usr/local/bin/mtproto-proxy")
DASHBOARD = os.getenv("MTPROTO_DASHBOARD_APP", "/opt/mtproto-proxy/monitor/server.py")


shutdown_requested = threading.Event()
restart_requested = threading.Event()
children_lock = threading.Lock()
proxy_proc: subprocess.Popen | None = None
dashboard_proc: subprocess.Popen | None = None


def log(message: str) -> None:
    line = f"[dockerdash] {message}"
    print(line, flush=True)
    try:
        PROXY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with PROXY_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def signal_handler(signum, _frame) -> None:
    if signum == signal.SIGHUP:
        restart_requested.set()
    else:
        shutdown_requested.set()


def write_pid(path: Path, pid: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{pid}\n", encoding="utf-8")


def stop_process(proc: subprocess.Popen | None, name: str, timeout: float = 10.0) -> None:
    if proc is None or proc.poll() is not None:
        return
    log(f"stopping {name} pid={proc.pid}")
    proc.terminate()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        log(f"killing {name} pid={proc.pid}")
        proc.kill()
        proc.wait(timeout=5)


def stream_proxy_output(proc: subprocess.Popen) -> None:
    if proc.stdout is None:
        return
    PROXY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with PROXY_LOG_PATH.open("a", encoding="utf-8") as f:
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            print(line, flush=True)
            f.write(line + "\n")
            f.flush()


def start_proxy() -> subprocess.Popen:
    if not CONFIG_PATH.is_file():
        raise SystemExit(
            f"missing config file: {CONFIG_PATH}. Mount one at /opt/mtproto-proxy/config.toml"
        )

    PROXY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    cmd = [PROXY_BIN, str(CONFIG_PATH)]
    log("starting proxy: " + " ".join(cmd))
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    write_pid(PROXY_PID_PATH, proc.pid)
    threading.Thread(target=stream_proxy_output, args=(proc,), daemon=True).start()
    return proc


def start_dashboard() -> subprocess.Popen:
    env = os.environ.copy()
    env["MTPROTO_DASHBOARD_CONTAINER"] = "1"
    env["MTPROTO_CONFIG_PATH"] = str(CONFIG_PATH)
    env["MTPROTO_PROXY_LOG"] = str(PROXY_LOG_PATH)
    env["MTPROTO_PROXY_PID"] = str(PROXY_PID_PATH)
    env["MTPROTO_SUPERVISOR_PID"] = str(SUPERVISOR_PID_PATH)
    cmd = [sys.executable, DASHBOARD]
    log("starting dashboard: " + " ".join(cmd))
    return subprocess.Popen(cmd, env=env)


def restart_proxy() -> None:
    global proxy_proc
    with children_lock:
        stop_process(proxy_proc, "proxy")
        proxy_proc = start_proxy()


def main() -> int:
    global proxy_proc, dashboard_proc

    signal.signal(signal.SIGHUP, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    write_pid(SUPERVISOR_PID_PATH, os.getpid())
    PROXY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROXY_LOG_PATH.touch(exist_ok=True)

    with children_lock:
        proxy_proc = start_proxy()
        dashboard_proc = start_dashboard()

    try:
        while not shutdown_requested.is_set():
            if restart_requested.is_set():
                restart_requested.clear()
                log("restart requested")
                restart_proxy()

            with children_lock:
                if proxy_proc is not None and proxy_proc.poll() is not None:
                    code = proxy_proc.returncode
                    log(f"proxy exited with code {code}; restarting in 2s")
                    time.sleep(2)
                    proxy_proc = start_proxy()

                if dashboard_proc is not None and dashboard_proc.poll() is not None:
                    code = dashboard_proc.returncode
                    log(f"dashboard exited with code {code}; restarting in 2s")
                    time.sleep(2)
                    dashboard_proc = start_dashboard()

            time.sleep(0.5)
    finally:
        with children_lock:
            stop_process(dashboard_proc, "dashboard", timeout=5)
            stop_process(proxy_proc, "proxy", timeout=10)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

