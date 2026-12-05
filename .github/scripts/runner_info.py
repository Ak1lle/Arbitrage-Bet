"""I2 (indagine prestazioni F1): caratteristiche del runner CI, solo diagnostica.

Uso: python3 .github/scripts/runner_info.py start|end <file.json>
- start: modello di CPU, vCPU visibili, frequenza dichiarata, memoria, limiti cgroup, hypervisor, contatori
  CPU di /proc/stat (incluso steal) all'inizio dei test;
- end: contatori a fine test e differenze (steal, iowait, CPU occupata), stampati nel log e nel riepilogo.
Non modifica nulla e non fa fallire il job (ogni lettura mancante è riportata come "n.d.").
"""

import json
import os
import platform
import sys
import time


def _read(path):
    try:
        with open(path) as fh:
            return fh.read()
    except OSError:
        return None


def _cpuinfo():
    text = _read("/proc/cpuinfo") or ""
    first = text.split("\n\n")[0]
    out = {}
    for line in first.splitlines():
        if ":" in line:
            k, v = (x.strip() for x in line.split(":", 1))
            if k in ("model name", "cpu MHz", "cache size", "vendor_id", "cpu family", "model", "stepping"):
                out[k] = v
            if k == "flags":
                out["hypervisor"] = "hypervisor" in v.split()
    out["processors"] = text.count("processor\t:")
    return out


def _stat():
    line = (_read("/proc/stat") or "cpu").splitlines()[0].split()
    names = ["user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal"]
    return {n: int(v) for n, v in zip(names, line[1:9], strict=False)}


def snapshot():
    return {
        "time": time.time(),
        "clk_tck": os.sysconf("SC_CLK_TCK"),
        "nproc": os.cpu_count(),
        "affinity": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "cpuinfo": _cpuinfo(),
        "meminfo_total_kb": next((int(x.split()[1]) for x in (_read("/proc/meminfo") or "").splitlines()
                                  if x.startswith("MemTotal")), None),
        "cgroup_cpu_max": (_read("/sys/fs/cgroup/cpu.max") or "n.d.").strip(),
        "loadavg": (_read("/proc/loadavg") or "n.d.").strip(),
        "kernel": platform.release(),
        "stat": _stat(),
        "runner": {k: os.environ.get(k) for k in ("RUNNER_NAME", "RUNNER_OS", "RUNNER_ARCH", "ImageVersion")},
    }


def main():
    mode, path = sys.argv[1], sys.argv[2]
    if mode == "start":
        data = {"start": snapshot()}
    else:
        data = json.loads(_read(path) or "{}")
        data["end"] = snapshot()
        if "start" in data:
            a, b = data["start"]["stat"], data["end"]["stat"]
            d = {k: b.get(k, 0) - a.get(k, 0) for k in b}
            total = sum(d.values()) or 1
            data["delta"] = {"seconds": round(data["end"]["time"] - data["start"]["time"], 1),
                             **{f"{k}_pct": round(100 * v / total, 2) for k, v in d.items()}}
    with open(path, "w") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    c = data.get(mode, {}).get("cpuinfo", {})
    line = (f"runner {mode}: CPU {c.get('model name', 'n.d.')} · {c.get('processors', 'n.d.')} vCPU · "
            f"{c.get('cpu MHz', 'n.d.')} MHz · hypervisor {c.get('hypervisor', 'n.d.')} · "
            f"cgroup {data[mode]['cgroup_cpu_max']} · load {data[mode]['loadavg']}")
    if mode == "end" and "delta" in data:
        dl = data["delta"]
        line += (f" · durata {dl['seconds']} s · steal {dl.get('steal_pct')}% · iowait {dl.get('iowait_pct')}% · "
                 f"idle {dl.get('idle_pct')}%")
    print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(f"- {line}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # diagnostica: mai bloccare il job
        print(f"runner_info: lettura non riuscita ({exc})")
