#!/bin/sh
# pairs.sh N GAME: starts a game and stops it again N times over the kit's own host. Runs on the kit.
# Each step gives one line: uptime, step, the host's HTTP status, and fes_feed's note of the FPGA load.
# "silent" is a start where the FPGA took the core, but the core never answered: its own clock stands still, which is another
# fault. The kit's software has loaded the Menu again by then (twice), so that line has the notes of each load since the start,
# and the loop goes on.
H=http://127.0.0.1:8787/api/v1 L=/sys/module/fes_feed/parameters/last D=/tmp/feed LOG=/run/fogcast/software/supervisor.log
post() { curl -sS -m 90 -o $D/answer -w '%{http_code}' -H 'Content-Type: application/json' -d "$2" $H/$1 2>$D/error; }
last() { [ -r $L ] && cat $L; }
line() { read up idle < /proc/uptime; echo "$up $*" | tr '\n' ' '; echo; }
idle() {
  n=0
  until curl -sS -m 10 $H/session | grep -q '"state":"idle"'; do
    n=$((n + 1)); [ $n -lt 60 ] || { echo "not idle after a minute"; exit 5; }
    sleep 1
  done
}
silences() { cat $LOG.1 $LOG 2>/dev/null | grep -c -e 'the core has not' -e 'the MiSTer core signature'; }
# Writes down every load that is over, because a silent start has several and only the last one can be asked for.
watch() {
  before=$(last)
  while sleep 1; do
    now=$(last)
    case "$now" in "$before"|"") ;; *' e0@'*) before=$now; echo "$now" >> $D/loads.txt ;; esac
  done
}
echo $$ > $D/pairs.pid
: > $D/loads.txt
watch & trap "kill $!" EXIT
trap 'exit 6' TERM
i=0
while [ $i -lt $1 ]; do
  i=$((i + 1)) quiet=$(silences) noted=$(wc -l < $D/loads.txt)
  code=$(post session/launch "{\"game_id\":\"$2\"}")
  if [ "$code" = 200 ]; then
    line start 200 "$(last)"
    sleep 1
    code=$(post session/stop '{}')
    line stop "$code" "$(last)"
    [ "$code" = 200 ] || { cat $D/answer $D/error; exit 4; }
    idle
  elif [ "$(silences)" -gt "$quiet" ] && ! dmesg | grep -q 'claim failed'; then
    idle; sleep 2
    line silent "$code" "$(tail -n +$((noted + 1)) $D/loads.txt)" "$(cat $D/answer)"
  else
    line start "$code" "$(last)" "$(cat $D/answer $D/error)"
    exit 4
  fi
done
