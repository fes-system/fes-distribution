#!/bin/sh
# pairs.sh N GAME [look]: starts a game and stops it again N times over the kit's own host. Runs on the kit.
# Each step gives one line: uptime, step, the host's HTTP status, how long its answer took, and fes_feed's note of the FPGA load.
# "silent" is a start where the FPGA took the core, but the core never answered: its own clock stands still, which is another
# fault. The kit's software has loaded the Menu again by then (twice), so that line has the notes of each load since the start,
# and the loop goes on.
# With "look" each start also gives two pictures of the core's own screen, 9 and 12 s after it (the test cartridge first draws after
# 5 to 8 s), in look/START-PICTURE.png with the host's headers beside them, and a line for each: the start, the picture, and the
# uptimes before and after it was taken. look/START.words has what peek found in the shell and on the core's serial line, several
# times in a start, and for a silent one the word that the runtime got in the end. From fes cdf8ef4c (PR 1065) on the runtime
# reads that line itself, so then peek finds nothing and the lines come from the runtime's events.
# With "look" a start can also be "failed": the FPGA took the core, but the start ended in another error than silence, or got no
# answer. Then the kit is brought back with Stop, and the loop goes on, but after the second such start it ends: "left" says how
# many starts are left out. For such a start and for a silent one look/START.log has the end of the log of the kit's software.
H=http://127.0.0.1:8787/api/v1 L=/sys/module/fes_feed/parameters/last D=/tmp/feed LOG=/run/fogcast/software/supervisor.log EVENTS=/run/mister-runtime.events.json
post() { curl -sS -m 90 -o $D/answer -w '%{http_code} %{time_total}' -H 'Content-Type: application/json' -d "$2" $H/$1 2>$D/error; }
last() { [ -r $L ] && cat $L; }
line() { read up idle < /proc/uptime; echo "$up $*" | tr '\n' ' '; echo; }
idle() {
  n=0
  until curl -sS -m 10 $H/session | grep -q '"state":"idle"'; do
    n=$((n + 1)); [ $n -lt 60 ] || { echo "not idle after a minute"; exit 5; }
    sleep 1
  done
}
recovered() {
  n=0
  until curl -sS -m 10 $H/session | grep -q '"state":"idle"'; do
    n=$((n + 1)); [ $n -lt 40 ] || return 1
    line wait "$n $(post session/stop '{}')"; sleep 5
  done
}
silences() { cat $LOG.1 $LOG 2>/dev/null | grep -c -e 'the core has not' -e 'the MiSTer core signature'; }
gave() { cat $LOG.1 $LOG 2>/dev/null | grep -o 'GPI 0x[0-9a-f]\{8\}'; }
said() { [ ! -r $EVENTS ] || tr '}' '\n' < $EVENTS | grep -o 'P=[0-9a-f]\{8\}'; }
events() {
  [ "$(said | wc -l)" -ge $spoke ] || spoke=0  # the runtime started again and has a new list
  said | tail -n +$((spoke + 1)) >> $D/look/$i.words
}
# Only while our core is on the FPGA and no other is due: peek must not read while one is loaded.
peek() { [ ! -x $D/peek ] || { read up idle < /proc/uptime; echo "at $up"; $D/peek; } >> $D/look/$i.words 2>&1; }
# As long as a start has no answer: 2 to 3 s after our core's load, and 3 s later. The kit's software gives a silent core 10 s.
early() {
  while [ "$(wc -l < $D/loads.txt)" = $noted ]; do sleep 1; [ -e $D/waiting ] || return; done
  for n in 1 2 3 4; do
    sleep 1
    [ -e $D/waiting ] && [ "$(wc -l < $D/loads.txt)" = $((noted + 1)) ] || return
    [ $n = 2 ] || [ $n = 3 ] || peek
  done
}
# What there is for a start that did not go well: the runtime's words, and the end of the log.
ended() {
  events
  gave | tail -n +$((given + 1)) >> $D/look/$i.words
  tail -n 400 $LOG > $D/look/$i.log
}
look() {
  peek; sleep 4; peek; sleep 4
  for n in 1 2; do
    read a idle < /proc/uptime
    curl -sS -m 20 -D $D/look/$i-$n.txt -o $D/look/$i-$n.png "$H/session/frame?source=raw&format=png" 2>/dev/null
    read b idle < /proc/uptime
    line look $i $n $a $b
    peek
    [ $n = 2 ] || sleep 3
  done
  events
}
# Writes down every load that is over, because a silent start has several and only the last one can be asked for.
watch() {
  before=$(last)
  while sleep 1; do
    now=$(last)
    case "$now" in "$before"|"") ;; *' e0@'*) before=$now; echo "$now" >> $D/loads.txt ;; esac
  done
}
echo $$ > $D/pairs.pid
rm -rf $D/look; mkdir $D/look
: > $D/loads.txt
watch & trap "kill $!" EXIT
trap 'exit 6' TERM
i=0 failed=0
while [ $i -lt $1 ]; do
  i=$((i + 1)) quiet=$(silences) noted=$(wc -l < $D/loads.txt) given=$(gave | wc -l) spoke=$(said | wc -l)
  touch $D/waiting; early & early=$!
  code=$(post session/launch "{\"game_id\":\"$2\"}"); took="${code#* } s" code=${code%% *}
  rm $D/waiting; wait $early
  if [ "$code" = 200 ]; then
    line start 200 "$took $(last)"
    sleep 1
    [ "${3:-}" != look ] || look
    code=$(post session/stop '{}'); took="${code#* } s" code=${code%% *}
    line stop "$code" "$took $(last)"
    [ "$code" = 200 ] || { cat $D/answer $D/error; exit 4; }
    idle
  elif [ "$(silences)" -gt "$quiet" ] && ! dmesg | grep -q 'claim failed'; then
    idle; sleep 2
    ended
    line silent "$code" "$took $(tail -n +$((noted + 1)) $D/loads.txt)" "$(cat $D/answer)"
  elif [ "${3:-}" = look ] && ! dmesg | grep -q 'claim failed'; then
    said=$(cat $D/answer $D/error)
    # No answer at all, and one load since the start: our core is still there, and the kit's software waits for it.
    if [ "$code" = 000 ] && [ "$(tail -n +$((noted + 1)) $D/loads.txt | wc -l)" = 1 ]; then peek; sleep 2; peek; fi
    recovered || { line start "$code" "$took $(last)" "$said"; exit 4; }
    sleep 2
    ended
    line failed "$code" "$took $(tail -n +$((noted + 1)) $D/loads.txt)" "$said"
    failed=$((failed + 1)); [ $failed -lt 2 ] || { line left $(($1 - i)); exit 0; }
  else
    line start "$code" "$took $(last)" "$(cat $D/answer $D/error)"
    exit 4
  fi
done
