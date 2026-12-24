#!/bin/bash
# run.sh [VAR=value ...]: plays feed_proof.py against the pretend kit, with JOB=clock clock_proof.py, with JOB=kernel kernel_proof.py, or with JOB=leftovers leftovers.py (LOOK=1: only a look).
# STOP=n: somebody stops the job after n seconds. SERIAL=TRWU8CBL: another kit; JOB=clock PLAIN=1: without the driver. The other settings are in fakekit.py, fakeboot.py and fakestore.py.
H=$(cd "$(dirname "$0")" && pwd); rm -rf /tmp/fk; mkdir -p /tmp/fk/bin /tmp/fk/root /tmp/fk/kernel /tmp/fk/fes/scripts/powerboat; cp $H/fakessh /tmp/fk/kssh; chmod +x /tmp/fk/kssh; F=${FES:?the fes checkout}
export SERIAL=TRWU8J8G; for x in "$@"; do export "$x"; done
fake() { printf '#!/bin/bash\n%s\n' "$2" > /tmp/fk/bin/$1; chmod +x /tmp/fk/bin/$1; }
fake insmod 'P=/tmp/fk/root/sys/module/fes_feed/parameters; mkdir -p $P; cd $P; for f in whole after pause_us random_us hog_us; do echo 0 > $f; done; echo 512 > piece_kib; echo 5000 > rest_us; echo "load 0: 0 bytes in pieces result 0:" > last; echo "nothing asked" > ask; echo "fes_feed 20480 0 - Live" > /tmp/fk/root/proc/modules'
fake rmmod 'rm -rf /tmp/fk/root/sys/module/fes_feed; : > /tmp/fk/root/proc/modules'; fake reboot 'curl -s -X POST http://127.0.0.1:28787/fake/reboot > /dev/null &'; fake sync true; fake pidof 'cat /tmp/fk/root/launcher'; fake dmesg 'cat /tmp/fk/root/dmesg'
fake sleep 'U=/tmp/fk/root/proc/uptime; if [ $1 -gt 2 ]; then read u i < $U; awk "BEGIN { printf \"%.2f 50.00\n\", $u + $1 }" > $U.$$ && mv $U.$$ $U; fi; /bin/sleep 0.01'
fake mount '[ "$2" = bind ] && cp "$3" "$4" || mkdir -p /tmp/fk/root/tmp/feed/debug/dynamic_debug'; fake umount 'rm -rf /tmp/fk/root/tmp/feed/debug'; fake uname 'echo 6.12.11-fes-de25-owner'
fake df 'printf "Filesystem 1K-blocks Used Available Use%% Mounted on\n/dev/mmcblk0p1 2000000 612704 1387296 31%% /media/fat\n"'; fake ip 'echo "    inet 127.0.0.1/24 brd 127.0.0.255 scope global eth0"'; fake software 'curl -s -X POST http://127.0.0.1:28787/fake/software > /dev/null'
printf '#!/bin/bash\n[ "$1" = --here ] && echo "peek runs here" || curl -s http://127.0.0.1:28787/fake/peek\n' > /tmp/fk/peek
[ -z "$NOMODULE" ] || fake insmod 'echo "insmod: Invalid argument" >&2; exit 1'
# The card's files, and the kernel build that comes to it: a small kernel that U-Boot can start.
B=/tmp/fk/root/media/fat; mkdir -p $B/FES $B/fogcast/releases; cp ${KERNEL:=/tmp/kfix/vmk/arch/arm64/boot/Image} /tmp/fk/kernel/Image; cp ${DTB:=/tmp/kfix/vm/board.dtb} /tmp/fk/kernel/de25-owner.dtb; cp $DTB $B/socfpga_agilex5_de25_nano.dtb
echo "script" > $B/boot.scr.uimg; for f in Image splash.rbf u-boot.itb FES/LINUX.ITB FES/BOOT.CFG; do echo "the kit's own $f" > $B/$f; done
ln -s $F/scripts/de25_restore.py /tmp/fk/fes/scripts/; ln -s $F/scripts/powerboat/de25_boot_rerecord.py /tmp/fk/fes/scripts/powerboat/; cp $H/stub_owner.py /tmp/fk/fes/scripts/de25_owner_image.py; cp $H/stub_serial.py /tmp/fk/fes/scripts/de25_serial_recovery.py
echo '{"version":1,"generation":7,"selected":"05783db8","receipts":{},"active_bundle":"05783db8","base_identity":"base"}' > /tmp/fk/root/software.json; printf '{"payload":{"format":1,"good":"%s","previous":"","pending":"%s","boot_id":"","trial_image":"","confirmed_image":""},"sha256":""}\n' abab $UPDATE > $B/fogcast/releases/state.json
printf '{"kernel": "6.12.11-fes-de25-owner", "kernel_image_sha256": "%s", "kernel_notes_sha256": "%s", "kernel_producer": "%040d", "image_producer": "%040d", "base_producer": "%040d"}\n' $(sha256sum < $B/Image | cut -d' ' -f1) $(echo "old kernel" | sha256sum | cut -d' ' -f1) 2 2 2 > /tmp/fk/record-old.json
package() { echo "core $1" | sha256sum | cut -d' ' -f1; }; for x in old a b; do echo "core $x" > /tmp/fk/$(package $x).fcore; done; export OLD=$(package old)
python3 -B $H/fakekit.py & trap "kill $!; pkill -f '[t]ail -n .1 -f /tmp/fk/root/kmsg'" EXIT; sleep 1; echo module > /tmp/fk/fes_feed.ko
python3 - > /tmp/fk/record.json <<'PY'
import hashlib, json, os, subprocess, re, pathlib
src = pathlib.Path("/home/user/fes-distribution/gameboy-kit-test/feed/feed_proof.py").read_text(); ns = {}; exec(src[src.index("NATIVE = "):src.index("AGENT = ")], ns)
native = subprocess.run(["/tmp/fk/kssh", "D25", ns["NATIVE"]], capture_output=True, text=True).stdout
print(json.dumps({"schema": 1, "kit_id": "de25-" + os.environ["SERIAL"][-3:].lower(), "serial": os.environ["SERIAL"], "target_id": "e2a51a4f-bae2-4041-a4e4-51f6774d4e45", "image_sha256": "ab" * 32, "kit_sw": "8dc8425c" if os.environ.get("OFFRECORD") else "05783db8", "boot_id": re.search("boot_id=(.*)", native)[1], "baseline_state_sha256": hashlib.sha256(native.encode()).hexdigest()}))
PY
export DE25_KSSH=/tmp/fk/kssh DE25_SERIAL=$SERIAL DE25_POOL_HELD=1 DE25_CLAIM_TOKEN=token DE25_RESTORE_BASELINE=/tmp/fk/record.json DE25_UART_LOCK=/tmp/fk/uart.lock
ARGS=(--run-dir /tmp/fk/run --fes /tmp/fk/fes --game fpga-grey) MODULE=(--module /tmp/fk/fes_feed.ko --sha256 $(sha256sum < /tmp/fk/fes_feed.ko | cut -d' ' -f1)); [ -z "$LIMIT" ] || ARGS+=(--silent-limit "$LIMIT")
case "$JOB" in
leftovers) RUN=($H/../leftovers.py "${ARGS[@]}" ${LOOK:+--look});;
kernel) RUN=($H/kernel.py "${ARGS[@]}" --kernel /tmp/fk/kernel --starts "${STARTS:-4}");;
clock) [ -z "$PLAIN" ] || MODULE=(--plain); [ "$PEEK" = 0 ] || MODULE+=(--peek /tmp/fk/peek); RUN=($H/../clock_proof.py --run-dir /tmp/fk/run --fes /tmp/fk/fes "${MODULE[@]}" ${LIMIT:+--silent-limit $LIMIT} ${UNPLUG:+--unplug $UNPLUG} --rounds "${ROUNDS:-old 2, a 3, b 2, a 1}" ${MUST:+--must $MUST})
	for x in old a b; do RUN+=(--package $x=/tmp/fk/$(package $x).fcore); done;;
*) RUN=($H/../feed_proof.py "${ARGS[@]}" "${MODULE[@]}"); [ -z "$ONLY" ] || RUN+=(--only "$ONLY");;
esac
python3 -B "${RUN[@]}" & P=$!
[ -z "$STOP" ] || (/bin/sleep $STOP; kill -TERM $P) &
wait $P; echo "exit $?"
