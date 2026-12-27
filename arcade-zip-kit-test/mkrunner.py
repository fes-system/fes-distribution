#!/usr/bin/env python3
"""claude: a copy of the installed DE25 runner with only the hooks this test needs. Refuses if an anchor changed."""
from pathlib import Path
N = Path(__file__).resolve().parent.parent; K = N / "kit"; s = Path("/home/deano/lander-hilq/hil-de25-core.sh").read_text()
def sub(old, new):
    global s
    if s.count(old) != 1: raise SystemExit(f"installed runner changed ({s.count(old)}x): {old[:70]}")
    s = s.replace(old, new)
sub('POLICY_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)', 'POLICY_DIR=/home/deano/lander-hilq  # claude: this is a run-local copy')
sub('ROOT=/home/deano/codex-jobs/de25-kit-parity-p3-20261116\n', f'ROOT={N}/root  # claude: scratch checkout of the tested commit\n')
sub('timeout 1800 python3 "$SMOKE_DRIVER" >"$SMOKE_LOG" 2>&1\n', f'C_KITFILES="$D/kitfiles" timeout 3000 python3 {K}/arkanoid.py "$SMOKE_DRIVER" >"$SMOKE_LOG" 2>&1\n')
sub('if [ "$VERIFIED" = 1 ]; then\n  menu_rc=0', f'''# claude: the test's files must be gone before the kit is released
if [ -e "$D/kitfiles/touched" ]; then
  python3 {K}/undo.py verify "$D/kitfiles" "$KIT" >"$D/out/kitfiles-verify.txt" 2>&1 || python3 {K}/undo.py undo "$D/kitfiles" "$KIT" >"$D/out/kitfiles-verify.txt" 2>&1 || {{ fail "test files on the kit not restored: $(tail -n 1 "$D/out/kitfiles-verify.txt")"; VERIFIED=0; }}
  tee -a "$D/logs/driver.log" < "$D/out/kitfiles-verify.txt"
fi
if [ "$VERIFIED" = 1 ]; then
  menu_rc=0''')
(K / "runner.sh").write_text(s); (K / "runner.sh").chmod(0o755)
