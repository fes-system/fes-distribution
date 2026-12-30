#!/bin/sh
# on the kit: kitrun.sh PACKAGE_ID
A=http://127.0.0.1:8787; F="/tmp/padlag/fogcast --api $A --json"; cd /tmp/padlag; ID=$1
val() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" | head -1; }
had=$(curl -s $A/api/v1/core-packages | grep -c "\"package_id\":\"$ID\"")
grep -o '"fogcast":"[0-9a-f]*' /run/fogcast/software/current/manifest.json; echo "had package: $had"
$F core-install $ID.fcore | head -c 300; echo
M=$($F core-media-install padlag.rom); echo "$M" | head -c 400; echo; M=$(echo "$M" | val media_id)
E=$($F core-entry "Pad lag test" $ID); echo "$E" | head -c 500; echo
G=$(echo "$E" | val game_id); [ -n "$G" ] || G=$(echo "$E" | val id)
curl -s -X PUT -H 'Content-Type: application/json' -d "{\"package_id\":\"$ID\",\"rom_id\":\"amiga-kickstart\",\"expected_media_id\":\"\",\"media_id\":\"$M\"}" $A/api/v1/library/core-entries/$G/rom | head -c 300; echo
for try in 1 2 3 4; do L=$($F launch $G); echo "$L" | head -c 400; echo
 case "$L" in *'"state":"active"'*) break;; esac; echo "launch $try failed"; sleep 10; done
sleep 45
./padlag last.frame
$F stop | head -c 200; echo; sleep 3
$F core-remove $G | head -c 200; echo
[ "$had" = 0 ] && curl -s -X DELETE $A/api/v1/target/core-packages/$ID | head -c 200; echo
curl -s -X DELETE $A/api/v1/library/storage/unused-media/$M | head -c 200; echo
curl -s $A/api/v1/session | grep -o '"state":"idle"' | head -1
