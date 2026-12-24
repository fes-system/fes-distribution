#!/bin/sh
# pairs.sh N GAME: starts a game and stops it again N times over the kit's own host. Runs on the kit.
# Each step gives one line: uptime, step, the host's HTTP status, and fes_feed's note of the FPGA load.
H=http://127.0.0.1:8787/api/v1 L=/sys/module/fes_feed/parameters/last D=/tmp/feed
post() { curl -sS -m 90 -o $D/answer -w '%{http_code}' -H 'Content-Type: application/json' -d "$2" $H/$1 2>$D/error; }
note() {
  read up idle < /proc/uptime
  echo "$up $1 $2 $([ -r $L ] && cat $L)"
  [ "$2" = 200 ] || { cat $D/answer $D/error; exit 4; }
}
echo $$ > $D/pairs.pid
i=0
while [ $i -lt $1 ]; do
  i=$((i + 1))
  note start "$(post session/launch "{\"game_id\":\"$2\"}")"
  sleep 1
  note stop "$(post session/stop '{}')"
  n=0
  until curl -sS -m 10 $H/session | grep -q '"state":"idle"'; do
    n=$((n + 1)); [ $n -lt 60 ] || { echo "not idle after a minute"; exit 5; }
    sleep 1
  done
done
