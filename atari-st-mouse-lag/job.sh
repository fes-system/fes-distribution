#!/bin/bash
# under the pool claim: job.sh LABEL=PACKAGE ... ; copies the tools, runs each package, takes the results
W=$HOME/fes-scratch/claude-atari-st-mouse-20261228; K=${DE25_SERIAL: -3}; S=$HOME/lander-hilq/kits/kssh; O=$W/out/$(date +%m%d-%H%M%S)-$K; mkdir -p $O
$S $K 'mkdir -p /tmp/lag'
put() { $S $K -i "cat > /tmp/lag/$2 && chmod 755 /tmp/lag/$2" < $1; }
put $W/tools/fogcast fogcast; put $W/tools/mouselag mouselag; put $W/tools/kitrun.sh kitrun.sh
for a in "$@"; do L=${a%%=*} P=${a#*=}; put $P $(basename $P); $S $K "sh /tmp/lag/kitrun.sh $L /tmp/lag/$(basename $P)" > $O/$L.log 2>&1
 $S $K "cat /tmp/lag/$L.frame" > $O/$L.frame; grep -q "RESULT settle n=" $O/$L.log || bad=1; done
$S $K 'rm -rf /tmp/lag'; echo $O > $W/out/last; exit ${bad:-0}
