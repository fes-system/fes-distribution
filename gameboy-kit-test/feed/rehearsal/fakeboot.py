"""fakeboot.py: the pretend kit's start, for kernel_proof.py. Its serial console is a pty whose name is in /tmp/fk/tty.
A start prints what J8G prints. In place of the U-Boot that starts Linux runs a real one: Ubuntu's u-boot-qemu on an emulated board, with the pretend card's FAT files on its disk.
In the first start only, MISS=1: nothing stops U-Boot's countdown, its input is lost. DEAF=1: U-Boot loses a character in the middle.
DEAD=1: the new kernel never comes on the network, and only the power switch helps. DEAD=key: the restart key of the serial console helps."""
import os, pathlib, pty, select, subprocess, threading, time

R = pathlib.Path("/tmp/fk/root"); FAT = R / "media/fat"; DISK = pathlib.Path("/tmp/fk/card.img")
FIRST = """U-Boot SPL 2025.01-gd0f8813fd6bf (Jun 27 2025 - 09:44:12 +0800)
Reset state: {why}
Trying to boot from MMC1
FES_DUALBOOT_TRAMPOLINE READY
U-Boot 2025.01-fes-dualboot (Jun 27 2025 - 01:40:35 +0000)socfpga_agilex5
Loading Environment from <NULL>... OK
Hit any key to stop autoboot:  0
FES dual-boot: query ok abi=1 cold_ready=1 boot_kind=0
FES dual-boot: launching linux (FES/LINUX.ITB)
FES_DUALBOOT_TRAMPOLINE EXEC linux
"""
master, slave = pty.openpty(); STARTS = []
pathlib.Path("/tmp/fk/tty").write_text(os.ttyname(slave))


def out(text):
    os.write(master, text.replace(b"\n", b"\r\n") if b"\r" not in text else text)


def card():
    """The pretend card's FAT files on a disk that U-Boot can read."""
    import struct
    with open(DISK, "wb") as f:
        f.truncate(512 << 20); mbr = bytearray(512); mbr[446:462] = struct.pack("<B3sB3sII", 0, b"\xfe\xff\xff", 12, b"\xfe\xff\xff", 2048, 409600); mbr[510:] = b"\x55\xaa"; f.seek(0); f.write(mbr)
    subprocess.run(["mkfs.vfat", "-F", "32", "--offset", "2048", DISK, "204800"], check=True, capture_output=True)
    subprocess.run(["mcopy", "-i", f"{DISK}@@1M", *(x for x in FAT.iterdir() if x.is_file()), "::"], check=True, env=os.environ | {"MTOOLS_SKIP_CHECK": "1"})


def boot(why, started):
    """One start. started(new) is called when the kernel runs: new is True if U-Boot started the other one."""
    STARTS.append(why); fault = os.environ if len(STARTS) == 1 else {}
    out(FIRST.format(why=why).encode()); card()
    u = subprocess.Popen(["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a57", "-m", "1024", "-nographic", "-monitor", "none", "-no-reboot", "-bios", "/usr/lib/u-boot/qemu_arm64/u-boot.bin", "-serial", "stdio", "-net", "none",
                          "-drive", f"file={DISK},if=none,id=sd,format=raw", "-device", "virtio-blk-device,drive=sd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    seen, sent, stopped, end = b"", 0, False, time.time() + 300
    while time.time() < end:
        ready = select.select([master, u.stdout], [], [], 1)[0]
        if master in ready:
            data = os.read(master, 4096); sent += len(data)
            if fault.get("DEAF") and sent > 60: data, sent = data[1:], -10**9
            if not fault.get("MISS"): u.stdin.write(data)
        if u.stdout in ready:
            if not (data := os.read(u.stdout.fileno(), 4096)): break  # the board reset itself
            out(data); seen += data
            stopped = stopped or b"\n=> " in seen
            if b"Scanning for bootflows" in seen or b"Starting kernel" in seen: break
    new = b"Starting kernel" in seen; u.kill()
    if not new and stopped: return boot("Warm", started)  # `reset` at the prompt
    if not new: out(b"Executing script at 81000000\nStarting kernel ...\n")
    if new and os.environ.get("DEAD"):
        while os.environ["DEAD"] == "key":
            if b"b" in os.read(master, 4096): return boot("Warm", started)
        return None
    time.sleep(1); out(b"[    0.000000] Booting Linux\n"); started(new)
