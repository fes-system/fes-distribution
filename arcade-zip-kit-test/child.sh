#!/bin/bash
# claude: under the de25_pool claim, with this run's copy of the installed runner.
[ "${DE25_POOL_HELD:-}" = 1 ] && [ -n "${DE25_SERIAL:-}" ] && [ -n "${DE25_CLAIM_TOKEN:-}" ] || exit 3
Q=/home/deano/fes-scratch/claude-arcade-zip
back(){ echo "given $DE25_SERIAL; $1, handing it back untouched"; echo NOTSTARTED > "$DE25_RUN_DIR/verdict"; touch "$DE25_RUN_DIR/handed-back"; exit 3; }
case "$DE25_SERIAL" in TRWJP4P7) back "that is Deano's own";; esac
KIT=${DE25_SERIAL: -3}; KIT=${KIT^^}; [ "$KIT" = J8G ] && KIT=D25; echo "$KIT" > "$DE25_RUN_DIR/claimed-kit"
$Q/kit/runner.sh "$KIT" main "$(git -C $Q/fes rev-parse HEAD)" $Q/kit/in "$DE25_RUN_DIR"; rc=$?
case "$(cat "$DE25_RUN_DIR/verdict" 2>/dev/null)" in PASS) exit 0;; NOTSTARTED) exit 3;; *) [ $rc = 0 ] && exit 1; exit $rc;; esac
