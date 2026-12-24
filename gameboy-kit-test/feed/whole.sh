#!/bin/bash
# whole.sh on|off [kit]: while a kit job runs, the kit hands each core to its FPGA in one go. Its present kernel sends it in
# pieces, and a late one can hang the FPGA until the kit's power is off (fes issue 96, fixed by fes PR 1070).
# Only inside a job of the kit queue: "on" before the job installs its software, "off" last, after its restore check, also
# when the job failed. "off" also shows how many loads there were and the times of the last one. Nothing stays on the kit.
# fes_feed.ko (built for the kit's kernel) lies beside this file.
set -u
here=$(dirname "$(readlink -f "$0")") kssh=${KSSH:-/home/deano/lander-hilq/kits/kssh} kit=${2:-D25} at=/sys/module/fes_feed
case ${1:-} in
on)
	"$kssh" "$kit" -i "[ -d $at ] && cat > /dev/null || { cat > /tmp/fes_feed.ko && insmod /tmp/fes_feed.ko; rm -f /tmp/fes_feed.ko; }; echo 1 > $at/parameters/whole; echo \"whole \$(cat $at/parameters/whole)\"" < "$here/fes_feed.ko" | grep -qx "whole Y" || { echo "whole.sh: the driver did not go in" >&2; exit 1; }
	echo "whole.sh: the kit hands each core over in one go" ;;
off)
	"$kssh" "$kit" "[ -d $at ] || { echo 'the driver was not in the kernel any more'; exit 0; }; cat $at/parameters/last; for n in 1 2 3 4 5 6; do rmmod fes_feed && break; sleep 5; done; [ ! -d $at ] && echo 'the driver is out again'" | sed 's/^/whole.sh: /'
	exit "${PIPESTATUS[0]}" ;;
*) echo "usage: whole.sh on|off [kit]" >&2; exit 2 ;;
esac
