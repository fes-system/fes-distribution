#!/bin/sh
# on the kit: kitrun.sh LABEL PACKAGE.fcore ; plays the core from the kit's own host, measures, undoes everything
A=http://127.0.0.1:8787; F="/tmp/lag/fogcast --api $A --json"; cd /tmp/lag; LABEL=$1; PKG=$2
ID=$(basename $PKG .fcore)
had=$(curl -s $A/api/v1/core-packages | grep -c "\"package_id\":\"$ID\"")
echo "$LABEL package $ID had=$had release=$(readlink -f /run/fogcast/software/current)"
$F core-install $PKG | head -c 300; echo
E=$($F core-entry "ST mouse lag test" $ID firmware); echo "$E" | head -c 400; echo
G=$(echo "$E" | sed -n 's/.*"game_id": *"\([^"]*\)".*/\1/p' | head -1); [ -n "$G" ] || G=$(echo "$E" | sed -n 's/.*"id": *"\([^"]*\)".*/\1/p' | head -1)
echo game=$G
$F launch $G | head -c 500; echo
sleep 20
$F screenshot --source raw --format png /tmp/lag/$LABEL-before.png | head -c 300; echo
timeout 120 ./mouselag
$F screenshot --source raw --format png /tmp/lag/$LABEL-after.png | head -c 200; echo
$F stop | head -c 300; echo
sleep 3
$F core-remove $G | head -c 200; echo
[ "$had" = 0 ] && curl -s -X DELETE $A/api/v1/target/core-packages/$ID | head -c 200; echo
curl -s $A/api/v1/session | grep -o '"state":"idle"' | head -1
