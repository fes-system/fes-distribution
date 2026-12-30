#!/bin/sh
# on the kit: kitrun.sh PACKAGE_ID [ours: the package is a leftover of an earlier run]
A=http://127.0.0.1:8787; F="/tmp/padlag/fogcast --api $A --json"; cd /tmp/padlag; ID=$1
val() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" | head -1; }
# the kit answers BUSY for a while after a stop
again() { for i in 1 2 3 4 5 6 7 8 9 10; do R=$("$@"); case "$R" in *BUSY*) sleep 5;; *) break;; esac; done; echo "$R" | head -c 300; echo; }
had=$(curl -s $A/api/v1/core-packages | grep -c "\"package_id\":\"$ID\"")
grep -o '"fogcast":"[0-9a-f]*' /run/fogcast/software/current/manifest.json; echo "had package: $had"
$F core-install $ID.fcore | head -c 100; echo
M=$($F core-media-install padlag.rom | val media_id); echo "media $M"
if [ -e game.hdf ]; then H=$($F core-hard-disk-install game.hdf | val media_id); echo "disk $H"; HD="0:hard-disk $H"; fi
G=$($F core-entry "Pad lag test" $ID $HD | val game_id); echo "game $G"
curl -s -X PUT -H 'Content-Type: application/json' -d "{\"package_id\":\"$ID\",\"rom_id\":\"amiga-kickstart\",\"expected_media_id\":\"\",\"media_id\":\"$M\"}" $A/api/v1/library/core-entries/$G/rom | head -c 300; echo
for try in 1 2 3 4; do L=$($F launch $G); echo "$L" | head -c 250; echo
 case "$L" in *'"state":"active"'*) if [ -e game.hdf ]; then mkdir -p rec; cd rec; ../padlag game "$(cat ../script)"; cd ..; else sleep 40; ./padlag last.frame; fi; break;; esac; echo "launch $try failed"; sleep 10; done
$F stop | head -c 100; echo
again $F core-remove $G
[ "$2" = ours ] && had=0
[ "$had" = 0 ] && again curl -s -X DELETE $A/api/v1/target/core-packages/$ID
echo "package still there: $(curl -s $A/api/v1/core-packages | grep -c "\"package_id\":\"$ID\"")"
again curl -s -X DELETE $A/api/v1/library/storage/unused-media/$M
[ -n "$H" ] && again curl -s -X DELETE $A/api/v1/library/storage/unused-media/$H
curl -s -X DELETE $A/api/v1/library/storage/unused-media/b91082e99486ad458ca8411031fefbb364b2e64525b1ba1b9b98255958bf0861 >/dev/null
curl -s $A/api/v1/session | grep -o '"state":"idle"' | head -1
