"""kernel.py: kernel_proof.py against the pretend kit. The emulated board's U-Boot has a virtio disk where the kit has its card, and no bridge."""
import pathlib, sys
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
import kernel_proof as k
real, told = k.Console.type, []


def typed(self, line, limit=60):
    if not told: told.append(1); [real(self, x) for x in ("setenv fdt_addr_r 0x48000000", "setenv mmcroot /dev/mmcblk0p2")]
    for kit, board in {"mmc 0:1": "virtio 0:1", "mmc rescan": "virtio scan", "bridge enable": "echo bridge"}.items(): line = line.replace(kit, board)
    return real(self, line, limit)


k.Console.type, k.PROMPT = typed, rb"\n=> "
k.SCRIPT = k.job.hashlib.sha256(b"script\n").hexdigest()
options = k.options()
k.ARGS = options.parse_args(); k.OUT = k.ARGS.run_dir.resolve()
k.job.run(k.ARGS, main=k.main)
