#!/usr/bin/env python3
"""Zo Computer Linux Client — AgentOS Hardware Control Dashboard"""
import curses
import locale
import os
import platform
import subprocess
import threading
import time
import json
import hashlib
import base64
import ssl
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"
API_BASE = "https://brodiblanco.zo.space"

def get_api(path):
    try:
        req = urllib.request.Request(f"{API_BASE}{path}", headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 (Linux x86_64) ZoComputer/1.0"})
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, context=ctx, timeout=5) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"error": str(e)}

def cmd_output(cmd, shell=False):
    try:
        if isinstance(cmd, str) and not shell:
            cmd = cmd.split()
        r = subprocess.run(cmd, capture_output=True, text=True, shell=shell, timeout=5)
        return r.stdout.strip() or r.stderr.strip() or ""
    except:
        return ""

def cpu_info():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        return cmd_output("uname -p")
    except:
        return "Unknown"

def mem_info():
    try:
        with open("/proc/meminfo") as f:
            mem = {}
            for line in f:
                if ":" in line:
                    k, v = line.split(":", 1)
                    mem[k.strip()] = int(v.strip().split()[0])
            total = mem.get("MemTotal", 0) // 1024
            free = mem.get("MemFree", 0) // 1024
            avail = mem.get("MemAvailable", free) // 1024
            used = total - avail
            return used, total
    except:
        return 0, 0

def disk_info():
    try:
        r = subprocess.run(["df", "-h", "/"], capture_output=True, text=True, timeout=5)
        line = r.stdout.strip().split("\n")[-1]
        parts = line.split()
        return parts[1], parts[2], parts[3], parts[4]
    except:
        return "N/A", "N/A", "N/A", "N/A"

def load_avg():
    try:
        with open("/proc/loadavg") as f:
            return f.read().strip().split()[:3]
    except:
        return ["0", "0", "0"]

def net_info():
    devs = []
    try:
        for dev in os.listdir("/sys/class/net"):
            addr_file = f"/sys/class/net/{dev}/address"
            if os.path.exists(addr_file):
                with open(addr_file) as f:
                    mac = f.read().strip()
                    state_file = f"/sys/class/net/{dev}/operstate"
                    state = "unknown"
                    if os.path.exists(state_file):
                        with open(state_file) as sf:
                            state = sf.read().strip()
                    speed = "N/A"
                    speed_file = f"/sys/class/net/{dev}/speed"
                    if os.path.exists(speed_file):
                        with open(speed_file) as sf:
                            s = int(sf.read().strip()) // 1000
                            speed = f"{s}Mbps"
                    devs.append(f"{dev}|{mac}|{state}|{speed}")
    except:
        pass
    return devs

def battery_info():
    bat = cmd_output("upower -i $(upower -e | grep BAT | head -1) 2>/dev/null | grep -E 'state|percentage|time to empty'", shell=True)
    return bat or "N/A"

def thermal_info():
    temps = []
    for zone in [f"/sys/class/thermal/thermal_zone{i}/temp" for i in range(10)]:
        try:
            with open(zone) as f:
                t = int(f.read().strip()) / 1000
                temps.append(f"{t:.1f}°C")
        except:
            pass
    if not temps:
        try:
            out = cmd_output("sensors -u 2>/dev/null | grep temp1_input | head -5", shell=True)
            for line in out.split("\n"):
                if "temp" in line:
                    try:
                        t = float(line.split(":")[1].strip())
                        temps.append(f"{t:.1f}°C")
                    except:
                        pass
        except:
            pass
    return ", ".join(temps[:5]) if temps else "N/A"

def gpu_info():
    try:
        out = cmd_output(["lspci"], shell=False)
        for line in out.split("\n"):
            if "VGA" in line or "Display" in line:
                return line.split(": ", 1)[-1].strip()
    except:
        pass
    return cmd_output("nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null", shell=True) or "N/A"

def usb_info():
    return cmd_output("lsusb 2>/dev/null | head -10", shell=True)

def service_info():
    return cmd_output("systemctl list-units --type=service --state=running --no-pager --no-legend 2>/dev/null | wc -l", shell=True)

def boot_time():
    try:
        with open("/proc/uptime") as f:
            uptime_sec = float(f.read().split()[0])
        return uptime_sec
    except:
        return 0

def proc_list():
    try:
        out = cmd_output("ps aux --no-headers --sort=-%cpu | head -15", shell=True)
        return out
    except:
        return ""

def agentos_status():
    data = get_api("/api/agentos/status")
    if "error" in data:
        return f"OFFLINE — {data['error']}"
    return (f"v{data.get('version','?')} | "
            f"{data.get('activeAgents',0)}/{data.get('totalAgents',0)} agents | "
            f"uptime {data.get('uptime','N/A')}")

def format_bytes(b):
    for unit in ["B","KB","MB","GB","TB"]:
        if b < 1024:
            return f"{b:.1f}{unit}"
        b /= 1024
    return f"{b:.1f}PB"

def format_uptime(seconds):
    d = int(seconds // 86400)
    h = int(seconds % 86400 // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    if d > 0:
        return f"{d}d {h}h {m}m"
    return f"{h}h {m}m {s}s"

class Dashboard:
    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.max_y, self.max_x = stdscr.getmaxyx()
        self.current_row = 0
        self.panels = []
        self.lock = threading.Lock()
        self.running = True
        self.agentos = "Connecting..."
        self.agentos_detail = ""
        self.hostname = platform.node()
        self.fqdn = platform.node()
        self.kernel = platform.release()
        self.os_name = " ".join(platform.linux_distribution()[:3]) or "Linux"
        self.boot_ts = time.time() - boot_time()
        locale.setlocale(locale.LC_ALL, "")

    def fetch_agentos(self):
        while self.running:
            try:
                data = get_api("/api/agentos/status")
                if "error" not in data:
                    with self.lock:
                        self.agentos = f"ONLINE v{data.get('version','?')}"
                        self.agentos_detail = (f"{data.get('activeAgents',0)}/{data.get('totalAgents',0)} agents | "
                            f"uptime {data.get('uptime','N/A')} | "
                            f"integrations: {', '.join(data.get('gateways',[]))}")
                else:
                    with self.lock:
                        self.agentos = f"OFFLINE: {data.get('error','?')}"
                        self.agentos_detail = ""
            except:
                with self.lock:
                    self.agentos = "CONNECTION ERROR"
                    self.agentos_detail = ""
            time.sleep(15)

    def draw_panel(self, y, x, h, w, title, lines, color=1):
        if y + h > self.max_y - 1 or x + w > self.max_x - 1:
            return
        try:
            self.stdscr.attron(curses.color_pair(color))
            self.stdscr.attron(curses.A_BOLD)
            self.stdscr.addstr(y, x, "┌" + "─" * (w - 2) + "┐")
            self.stdscr.attroff(curses.A_BOLD)
            title_str = f" {title} "
            self.stdscr.addstr(y, x + 1, title_str)
            self.stdscr.addstr(y, x + w - 1, "│")
            for i, line in enumerate(lines[:h - 2]):
                if y + 1 + i < self.max_y - 1:
                    content = (line[:w - 3] + "…") if len(line) > w - 3 else line
                    self.stdscr.addstr(y + 1 + i, x, "│")
                    self.stdscr.addstr(y + 1 + i, x + w - 1, "│")
                    self.stdscr.addstr(y + 1 + i, x + 1, content)
            self.stdscr.attron(curses.color_pair(color))
            self.stdscr.attron(curses.A_BOLD)
            self.stdscr.addstr(y + h - 1, x, "└" + "─" * (w - 2) + "┘")
            self.stdscr.attroff(curses.A_BOLD)
            self.stdscr.attrset(0)
        except curses.error:
            pass

    def draw_top_bar(self):
        try:
            self.stdscr.attron(curses.color_pair(3))
            self.stdscr.attron(curses.A_BOLD)
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            bar = f" Zo Computer Linux {VERSION} │ AgentOS: {self.agentos} │ {ts} ".ljust(self.max_x - 1)
            self.stdscr.addstr(0, 0, bar[:self.max_x - 1])
            self.stdscr.attroff(curses.A_BOLD)
            self.stdscr.attrset(0)
        except curses.error:
            pass

    def draw_bottom_bar(self):
        try:
            self.stdscr.attron(curses.color_pair(2))
            self.stdscr.addstr(self.max_y - 1, 0, "[Q] Quit  [↑↓] Scroll  [R] Refresh  [L] AgentOS Live  ".ljust(self.max_x - 1))
            self.stdscr.attroff(curses.color_pair(2))
        except curses.error:
            pass

    def refresh_data(self):
        self.max_y, self.max_x = self.stdscr.getmaxyx()
        cpu = cpu_info()
        used_mem, total_mem = mem_info()
        dtotal, dused, davail, dpercent = disk_info()
        la1, la5, la15 = load_avg()
        nets = net_info()
        bat = battery_info()
        therm = thermal_info()
        gpu = gpu_info()
        usb = usb_info()
        proc_count = cmd_output("ps aux --no-headers | wc -l", shell=True)
        uptime_s = boot_time()

        # System panel (top-left)
        sys_lines = [
            f"Hostname:  {self.hostname}",
            f"OS:        {self.os_name}",
            f"Kernel:    {self.kernel}",
            f"Machine:   {platform.machine()}",
            f"Uptime:    {format_uptime(uptime_s)}",
            f"Boot:      {datetime.fromtimestamp(self.boot_ts).strftime('%Y-%m-%d %H:%M:%S')}",
            f"Load Avg:  {la1} / {la5} / {la15}",
        ]
        self.draw_panel(1, 0, 10, self.max_x // 2 - 1, "SYSTEM", sys_lines, 1)

        # Performance panel (top-right)
        perf_lines = [
            f"CPU:       {cpu}",
            f"RAM:       {format_bytes(used_mem*1024)} / {format_bytes(total_mem*1024)} ({used_mem*100//total_mem if total_mem else 0}%)",
            f"Disk:      {dused} / {dtotal} ({dpercent})",
            f"Thermal:   {therm}",
            f"GPU:       {gpu}",
            f"Processes: {proc_count}",
        ]
        self.draw_panel(1, self.max_x // 2, 10, self.max_x // 2 + 1, "PERFORMANCE", perf_lines, 3)

        # Hardware panel (middle-left)
        hw_lines = [f"NET {n}: {d}" for n, d in enumerate(nets[:4])]
        if not hw_lines:
            hw_lines = ["No network devices found"]
        hw_lines += [f"Battery:   {battery_info()[:self.max_x//2-5]}"]
        self.draw_panel(11, 0, 10, self.max_x // 2 - 1, "HARDWARE", hw_lines, 2)

        # AgentOS panel (middle-right)
        agentos_lines = []
        with self.lock:
            agentos_lines.append(f"Status:    {self.agentos}")
            if self.agentos_detail:
                for i in range(0, len(self.agentos_detail), self.max_x // 2 - 18):
                    agentos_lines.append(f"           {self.agentos_detail[i:i+self.max_x//2-18]}")
            else:
                agentos_lines.append("Status:    OFFLINE")
        agentos_lines += [
            f"API:       {API_BASE}",
            f"Widget:    /api/agentos/widget",
            f"Agents:   /api/agentos/agents",
            f"WorkQ:    /api/agentos/workqueue",
        ]
        self.draw_panel(11, self.max_x // 2, 10, self.max_x // 2 + 1, "AGENTOS", agentos_lines, 4)

        # USB / Services panel (bottom)
        svc_count = service_info()
        usb_lines = (usb[:self.max_x - 4].split("\n"))[:4] if usb else ["No USB devices"]
        svc_lines = [f"Running services: {svc_count}"]
        self.draw_panel(21, 0, 7, self.max_x - 1, f"SERVICES & USB  │  Zo Computer Linux {VERSION} by Bxthre3 Inc", svc_lines + usb_lines, 2)

        self.draw_top_bar()
        self.draw_bottom_bar()

    def run(self):
        curses.curs_set(0)
        curses.noecho()
        curses.cbreak()
        self.stdscr.nodelay(True)
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, curses.COLOR_BLACK)     # panels
        curses.init_pair(2, curses.COLOR_GREEN, curses.COLOR_BLACK)    # hardware
        curses.init_pair(3, curses.COLOR_MAGENTA, curses.COLOR_BLACK)  # performance
        curses.init_pair(4, curses.COLOR_YELLOW, curses.COLOR_BLACK)   # agentos
        self.stdscr.bkgd(curses.COLOR_BLACK)
        self.stdscr.clear()

        t = threading.Thread(target=self.fetch_agentos, daemon=True)
        t.start()

        while True:
            self.refresh_data()
            self.stdscr.refresh()
            try:
                key = self.stdscr.getch()
                if key in [ord("q"), ord("Q"), 27]:
                    break
                elif key in [curses.KEY_RESIZE]:
                    curses.resizeterm(*self.stdscr.getmaxyx())
            except curses.exception:
                pass
            time.sleep(1)
        self.running = False

if __name__ == "__main__":
    try:
        locale.setlocale(locale.LC_ALL, "")
        curses.wrapper(Dashboard)
    except KeyboardInterrupt:
        pass
    print("Zo Computer Linux — Goodbye!")
