#!/bin/bash
# run.sh [VAR=value ...]: plays feed_proof.py against the pretend kit
H=$(cd "$(dirname "$0")" && pwd); rm -rf /tmp/fk; mkdir -p /tmp/fk/bin /tmp/fk/root; cp $H/fakessh /tmp/fk/kssh; chmod +x /tmp/fk/kssh; F=${FES:?the fes checkout}
fake() { printf '#!/bin/bash\n%s\n' "$2" > /tmp/fk/bin/$1; chmod +x /tmp/fk/bin/$1; }
fake insmod 'P=/tmp/fk/root/sys/module/fes_feed/parameters; mkdir -p $P; cd $P; for f in whole after pause_us random_us hog_us; do echo 0 > $f; done; echo 512 > piece_kib; echo 5000 > rest_us; echo "load 0: 0 bytes in pieces result 0:" > last; echo "nothing asked" > ask; echo "fes_feed 20480 0 - Live" > /tmp/fk/root/proc/modules'
fake rmmod 'rm -rf /tmp/fk/root/sys/module/fes_feed; : > /tmp/fk/root/proc/modules'; fake reboot 'curl -s -X POST http://127.0.0.1:28787/fake/reboot > /dev/null &'; fake sync true; fake pidof 'echo 321'; fake sleep '/bin/sleep 0.01'; fake dmesg 'echo "[1.0] kernel"'
fake mount 'mkdir -p /tmp/fk/root/tmp/feed/debug/dynamic_debug'; fake umount 'rm -rf /tmp/fk/root/tmp/feed/debug'; fake uname 'echo 6.12.11-fes-de25-owner'
case "$*" in *NOMODULE=1*) fake insmod 'echo "insmod: Invalid argument" >&2; exit 1';; esac
env "$@" python3 -B $H/fakekit.py & trap "kill $!" EXIT; sleep 1; echo module > /tmp/fk/fes_feed.ko
python3 - > /tmp/fk/record.json <<'PY'
import hashlib, json, subprocess, re, pathlib
src = pathlib.Path("/home/user/fes-distribution/gameboy-kit-test/feed/feed_proof.py").read_text(); ns = {}; exec(src[src.index("NATIVE = "):src.index("AGENT = ")], ns)
native = subprocess.run(["/tmp/fk/kssh", "D25", ns["NATIVE"]], capture_output=True, text=True).stdout
print(json.dumps({"schema": 1, "kit_id": "de25-j8g", "serial": "TRWU8J8G", "target_id": "e2a51a4f-bae2-4041-a4e4-51f6774d4e45", "image_sha256": "ab" * 32, "kit_sw": "05783db8", "boot_id": re.search("boot_id=(.*)", native)[1], "baseline_state_sha256": hashlib.sha256(native.encode()).hexdigest()}))
PY
case "$*" in *OFFRECORD=1*) sed -i 's/05783db8/8dc8425c/' /tmp/fk/record.json;; *STOP=1*) (sleep 27; pkill -TERM -P $$ -f "[f]eed_proof.py") & esac
MORE=(); for v in "$@"; do case "$v" in ONLY=*) MORE+=(--only "${v#*=}");; LIMIT=*) MORE+=(--silent-limit "${v#*=}");; esac; done
env "$@" DE25_KSSH=/tmp/fk/kssh DE25_SERIAL=TRWU8J8G DE25_POOL_HELD=1 DE25_CLAIM_TOKEN=token DE25_RESTORE_BASELINE=/tmp/fk/record.json python3 -B $H/../feed_proof.py --run-dir /tmp/fk/run --module /tmp/fk/fes_feed.ko --sha256 $(sha256sum < /tmp/fk/fes_feed.ko | cut -d' ' -f1) --game fpga-grey --restore-tool $F/scripts/de25_restore.py --rerecord-tool $F/scripts/powerboat/de25_boot_rerecord.py "${MORE[@]}"
echo "exit $?"
