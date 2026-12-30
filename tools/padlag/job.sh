#!/bin/bash
# under the pool claim: job.sh PACKAGE.fcore ROM ; plays the diagnostic ROM on the kit's own host, measures, puts the kit back
W=$(cd "$(dirname "$0")" && pwd); K=${DE25_SERIAL: -3}; S=$HOME/lander-hilq/kits/kssh
[ "${K^^}" != 3BD ] || { echo "this kit takes no test jobs"; exit 3; }
O=$W/out/$(date +%m%d-%H%M%S)-$K; mkdir -p "$O"; P=$1
put() { $S $K -i "cat > /tmp/padlag/$2 && chmod 755 /tmp/padlag/$2" < "$1"; }
trap '$S $K "rm -rf /tmp/padlag"' EXIT
$S $K 'mkdir -p /tmp/padlag'
put $W/fogcast-cli fogcast; put $W/padlag padlag; put $W/kitrun.sh kitrun.sh; put "$P" $(basename $P); put "$2" padlag.rom
if [ -n "$HDF" ]; then put "$HDF" game.hdf; put "$SCRIPT" script; fi
if [ -n "$STREAM" ]; then # a viewer like the monitor page, on this machine
 IP=$($S $K 'echo $SSH_CONNECTION' | cut -d' ' -f3); T=$($S $K "grep '^token' /media/fat/fogcast/agent.toml | cut -d= -f2 | xargs")
 (while :; do curl -s -m 600 -H @<(echo "Authorization: Bearer $T") "http://$IP:8182/v1/display/stream?source=$STREAM&format=raw&fps=30" | tail -c +1 | wc -c; sleep 2; done > $O/stream.log) & V=$!
 trap 'pkill -P $V; kill $V; $S $K "rm -rf /tmp/padlag"' EXIT
fi
$S $K "sh /tmp/padlag/kitrun.sh $(basename $P .fcore) $([ -e $W/leftover-$K ] && echo ours)" > $O/run.log 2>&1; rm -f $W/leftover-$K
if [ -n "$HDF" ]; then $S $K 'cd /tmp/padlag/rec && tar cf - .' > $O/rec.tar; else $S $K 'cat /tmp/padlag/last.frame' > $O/last.frame; fi; $S $K 'tail -n 150 /run/fogcast/software/supervisor.log' > $O/kit.log
echo $O > $W/out/last; $S $K 'grep -c "gamepad \\"Sony" /run/fogcast/software/supervisor.log' >> $O/run.log; grep -q "RESULT stick circles" $O/run.log
