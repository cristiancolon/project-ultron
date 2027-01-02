#!/usr/bin/env python3
"""Report whether this host can start the planned optional QEMU guest lanes."""

import json
import os
import platform
import shutil
import subprocess


def main() -> None:
    binary = shutil.which("qemu-system-aarch64")
    result = {
        "host_architecture": platform.machine(),
        "qemu_binary": binary,
        "kvm_device_present": os.path.exists("/dev/kvm"),
        "kvm_accessible": os.access("/dev/kvm", os.R_OK | os.W_OK),
        "raspi4b_machine_listed": False,
        "virt_machine_listed": False,
        "qemu_version": None,
    }
    if binary:
        version = subprocess.run([binary, "--version"], capture_output=True, text=True, check=True)
        machines = subprocess.run([binary, "-machine", "help"], capture_output=True, text=True, check=True)
        result["qemu_version"] = version.stdout.splitlines()[0]
        result["raspi4b_machine_listed"] = any(line.lstrip().startswith("raspi4b ") for line in machines.stdout.splitlines())
        result["virt_machine_listed"] = any(line.lstrip().startswith("virt ") for line in machines.stdout.splitlines())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
