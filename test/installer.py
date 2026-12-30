"""Drive the stock live installer through QEMU input and framebuffer only."""
import csv
import json
import re
import secrets
import socket
import string
import subprocess as sp
import sys
import time
import tempfile
from contextlib import contextmanager


def machine(work, iso=None):
    args = ["qemu-system-x86_64", "-enable-kvm", "-serial", f"file:{work}/serial", "-m", "4096", "-smp", "2",
            "-display", "none", "-vga", "std", "-usb", "-device", "usb-tablet",
            "-nic", "user,model=virtio-net-pci", "-qmp", f"unix:{work}/mon,server=on,wait=off",
            "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
            "-drive", f"if=pflash,format=raw,file={work}/vars.fd",
            "-drive", f"file={work}/disk.raw,format=raw,if=virtio"]
    if iso:
        return args + ["-cdrom", iso, "-boot", "order=d"]
    return args + ["-fw_cfg", f"name=opt/check,file={work}/check"]


@contextmanager
def boot(work, iso=None):
    global stream
    with sp.Popen(machine(work, iso)) as vm, socket.socket(socket.AF_UNIX) as sock:
        try:
            sock.settimeout(15)
            for _ in range(100):
                if vm.poll() is not None:
                    raise RuntimeError("QEMU stopped")
                try:
                    sock.connect(work + "/mon")
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    time.sleep(.1)
            with sock.makefile("rwb", buffering=0) as stream:
                json.loads(stream.readline())
                command("qmp_capabilities")
                yield
        finally:
            vm.terminate()
            vm.wait(timeout=20)


def command(name, **args):
    stream.write(json.dumps(dict(execute=name, arguments=args)).encode() + b"\n")
    while True:
        reply = json.loads(stream.readline())
        if "error" in reply:
            raise RuntimeError(reply["error"]["class"])
        if "return" in reply:
            return reply["return"]


def press(*keys):
    for key in keys:
        command("send-key", keys=[dict(type="qcode", data=k) for k in key.split("-")],
                **{"hold-time": 35})
        time.sleep(.09)


def type_line(value):
    names = {" ": "spc", "/": "slash", "-": "minus", "_": "shift-minus", ";": "semicolon", ".": "dot", "S": "shift-s"}
    press(*(names.get(c, c) for c in value), "ret")


def click(x, y):
    events = [dict(type="abs", data=dict(axis=a, value=v)) for a, v in zip("xy", (x, y))]
    command("input-send-event", events=events)
    time.sleep(.3)
    for down in (True, False):
        command("input-send-event", events=[dict(type="btn", data=dict(button="left", down=down))])
        time.sleep(.15)
    # The next page has its button in the same place; a pointer left there hides the word from the reader.
    command("input-send-event", events=[dict(type="abs", data=dict(axis=axis, value=32767)) for axis in "xy"])


def screen(stage, pattern, seconds=90, button=None):
    print(stage, flush=True)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(2)
        frame = scratch + "/frame.ppm"
        command("screendump", filename=frame)
        # Keep account entry and console frames out of the uploaded diagnostics.
        private = stage in {"account", "shell", "sudo"}
        image = scratch + "/private.png" if private else f"shots/install-{stage}.png"
        sp.run(["convert", frame, "-resize", "200%", "-colorspace", "Gray", image], check=True)
        # On grey pages the reader skips some buttons; in pure black and white it finds them.
        sharp = scratch + "/sharp.png"
        sp.run(["convert", image, "-threshold", "60%", sharp], check=True)
        rows = []
        for source in (image, sharp):
            data = sp.check_output(["tesseract", source, "stdout", "--psm", "11", "tsv"],
                                   stderr=sp.DEVNULL, text=True)
            rows += csv.DictReader(data.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)
        words = [r for r in rows if r["text"]]
        text = " ".join(r["text"] for r in words)
        if re.search("installation failed", text, re.I):
            raise RuntimeError(f"{stage}: the installer reports a failure")
        if not re.search(pattern, text, re.I):
            continue
        if button:
            targets = [r for r in words if re.fullmatch(button, r["text"], re.I)]
            if not targets:
                continue
            row = targets[-1]
            click(*(int(32767 * (int(row[a]) + int(row[b])/2) / int(rows[0][b]))
                    for a, b in [("left", "width"), ("top", "height")]))
        return
    raise TimeoutError(stage)


def verdict(path, seconds=240):
    """Wait for the result that installed.sh sends through the serial port, and pass only on SYSTEMVERIFIED."""
    print("verified", flush=True)
    end = time.monotonic() + seconds
    lines = []
    while time.monotonic() < end and not {"SYSTEMVERIFIED", "CHECKFAILED"} & set(lines):
        time.sleep(2)
        with open(path, errors="replace") as log:
            lines = [line.strip() for line in log]
    print(*(line for line in lines if re.match("ok |FAIL ", line)), sep="\n", flush=True)
    if "SYSTEMVERIFIED" not in lines or "CHECKFAILED" in lines:
        raise RuntimeError("the installed system did not pass its check")


def run(work, iso):
    secret = "".join(secrets.choice(string.ascii_lowercase) for _ in range(18))
    with boot(work, iso):
        screen("live", "model runner|computer", 300)
        press("alt-f2")
        time.sleep(2)
        type_line("gtk-launch calamares-install-debian")
        screen("welcome", "welcome", button="Next")
        screen("location", "region|zone", button="Next")
        screen("keyboard", "keyboard model|type here", button="Next")
        screen("partition", "erase disk", button="Erase")
        screen("erase", "erase disk", button="Next")
        screen("users", "your name|full name")
        # Calamares derives the login and host from the full name.
        press(*"tester", "tab", "tab", "tab", *secret, "tab", *secret)
        screen("account", "tester", button="Next")
        screen("summary", "summary|overview", button="Install")
        try:
            screen("finished", "all done|successfully installed|installation is complete", 1500)
        except Exception:
            # Bring the installer's own log out through the serial port; the window hides most of it.
            press("alt-f2")
            time.sleep(2)
            type_line("xfce4-terminal")
            time.sleep(6)
            type_line("sudo cp /root/.cache/calamares/session.log /dev/ttyS0")
            time.sleep(15)
            sp.run(["cp", work + "/serial", "shots/installer.log"], check=True)
            raise
    with boot(work):
        screen("greeter", "log in|login|sign in|tester", 300)
        press("ctrl-alt-f3")
        screen("console", "login")
        type_line("tester")
        screen("auth", "password")
        type_line(secret)
        time.sleep(4)
        type_line("id -un")
        screen("shell", "tester@|tester.*[$]|un tester")
        type_line("sudo -i")
        screen("sudo", "password for tester")
        type_line(secret)
        time.sleep(3)
        type_line("modprobe qemu_fw_cfg")
        type_line("bash /sys/firmware/qemu_fw_cfg/by_name/opt/check/raw")
        verdict(work + "/serial")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=sys.argv[1]) as scratch:
        run(*sys.argv[1:])
