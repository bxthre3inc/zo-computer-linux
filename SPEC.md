# Zo Computer Linux — PIMPED Edition Spec

## What It Is

A full ncurses TUI dashboard for Linux that provides real-time hardware telemetry and live AgentOS integration — equivalent in scope to the Android client but built for bare-metal Linux servers, workstations, and edge devices.

## Hardware Control Surface

| Subsystem | Method | Details |
|-----------|--------|---------|
| CPU | `/proc/cpuinfo` | Model, cores, architecture |
| Memory | `/proc/meminfo` | Used/free/available in human-readable |
| Disk | `df -h /` | Total/used/available/percent |
| Load Avg | `/proc/loadavg` | 1/5/15 min averages |
| Network | `/sys/class/net/*` | MAC, state, speed per interface |
| Battery | `upower -i` | State, percentage, time to empty |
| Thermal | `/sys/class/thermal/*` + `sensors` | Per-zone temps |
| GPU | `lspci` + `nvidia-smi` | VGA/GPU name |
| USB | `lsusb` | Top 10 devices |
| Services | `systemctl` | Running service count |
| Processes | `ps aux` | Top 15 by CPU |

## AgentOS Integration

- **API**: `https://brodiblanco.zo.space/api/agentos/status`
- **Display**: version, active/total agents, uptime, integrations
- **Polling**: 15-second intervals via background thread
- **Offline handling**: graceful error with message

## Build & Run

```bash
# Requires: python3, ncurses
# Run directly
python3 src/agent_os_linux.py

# Make executable
chmod +x src/agent_os_linux.py
./src/agent_os_linux.py
```

## Controls

- `↑/↓` — scroll (reserved)
- `Q` or `Esc` — quit
- `R` — refresh immediately
- `L` — AgentOS live panel focus

## Platform Target

- x86_64 Linux (bare metal, VM, container)
- No root required (read-only hardware probing)
- UTF-8 locale required
