#!/bin/bash
# under the pool claim: job.sh PACKAGE.fcore ROM ; plays the diagnostic ROM on the kit's own host, measures, puts the kit back
W=$(cd "$(dirname "$0")" && pwd); K=${DE25_SERIAL: -3}; S=$HOME/lander-hilq/kits/kssh
[ "${K^^}" != 3BD ] || { echo "this kit takes no test jobs"; exit 3; }
O=$W/out/$(date +%m%d-%H%M%S)-$K; mkdir -p "$O"; P=$1
put() { $S $K -i "cat > /tmp/padlag/$2 && chmod 755 /tmp/padlag/$2" < "$1"; }
trap '$S $K "rm -rf /tmp/padlag"' EXIT
$S $K 'mkdir -p /tmp/padlag'
put $W/fogcast-cli fogcast; put $W/padlag padlag; put $W/kitrun.sh kitrun.sh; put "$P" $(basename $P); put "$2" padlag.rom
$S $K "sh /tmp/padlag/kitrun.sh $(basename $P .fcore)" > $O/run.log 2>&1
$S $K 'cat /tmp/padlag/last.frame' > $O/last.frame; $S $K 'tail -n 150 /run/fogcast/software/supervisor.log' > $O/kit.log
echo $O > $W/out/last; grep -q "RESULT stick circles" $O/run.log
