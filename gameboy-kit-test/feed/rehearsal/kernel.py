"""kernel.py: kernel_proof.py against the pretend kit. The emulated board's U-Boot has a virtio disk where the kit has its card, and no bridge."""
import fcntl, os, pathlib, sys
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import kernel_proof as k
real, runs, ready, told = k.Console.type, k.runs, k.job.wait_ready, []


def typed(self, line, limit=60):
    if not told: told.append(1); [real(self, x) for x in ("setenv fdt_addr_r 0x48000000", "setenv mmcroot /dev/mmcblk0p2")]
    for kit, board in {"mmc 0:1": "virtio 0:1", "mmc rescan": "virtio scan", "bridge enable": "echo bridge"}.items(): line = line.replace(kit, board)
    return real(self, line, limit)


k.Console.type, k.PROMPT = typed, rb"\n=> "
k.runs = lambda notes, limit: runs(notes, min(limit, 45) if limit < 3600 else limit)  # nobody wants to wait for the kit's own limits here
k.job.wait_ready = lambda limit=900: ready(min(limit, 60))
k.SCRIPT = k.job.hashlib.sha256(b"script\n").hexdigest()
k.users = lambda fd: set()  # the pretend kit has both ends of its console
lock = k.UART_LOCK.open("a")
if not os.environ.get("NOLOCK"): fcntl.flock(lock, fcntl.LOCK_EX)  # what the kit queue does
options = k.options()
k.ARGS = options.parse_args(); k.OUT = k.ARGS.run_dir.resolve()
k.job.run(k.ARGS, main=k.main)
