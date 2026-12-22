#!/usr/bin/env python3
"""Insert the notice step into the prepared test-branch workflow.

The campaign's content-only workflow template builds the package with the
pin's `cargo horizon-mod build`, which packs only `horizon-mod.toml`,
`assets/` and `data/`. The registry's mvs 0.1.0 record names the
notice-carrying file, so the delivered artifact must have `LICENSE`,
`COPYING` and `LICENSE-NOTICE.md` appended (`tools/notice.py --recorded`).

The shared content template
(`ports/_shared/github-actions/template-pipeline-content.yml`) now carries
the step itself, guarded by the presence of `tools/notice.py` and
`tools/notice-entries.json` (other content ports are unchanged). This tool
is therefore the idempotent check and the fallback for a prepared branch cut
before that template change:

    python3 tools/hosted_notice_step.py .github/workflows/test-pipeline.yml
    python3 tools/hosted_notice_step.py --check .github/workflows/test-pipeline.yml

The ladder step appends the notices to the package before `check`/`fits` and
before it is uploaded as `hmod-package-<runid>` (the file `gh-slice.sh
mirror` deploys); the e2e job appends them to the package it builds for the
harness preconditions, so `verify_content.py`'s notice rule reads the same
bytes in game.
"""
import argparse
from pathlib import Path

MARKER = 'tools/notice.py" --recorded'

LADDER_ANCHOR = ('          { [ "$sha1" = "$sha2" ] && [ "$cmp_code" -eq 0 ] && [ -n "$sha1" ]; } '
                 '|| { echo "::error::package builds differ"; exit 1; }')
LADDER_STEP = '''          # The delivered .hmod carries the licence notices the registry's 0.1.0 record names
          # (the pin's build packs only manifest+assets+data). The entries are recorded, so
          # the result is byte-identical on any zlib.
          python3 "$GITHUB_WORKSPACE/tools/notice.py" --recorded "$GITHUB_WORKSPACE/tools/notice-entries.json" \\
            --expect-recorded "$hmod" \\
            | tee "$RUNNER_TEMP/notice.log"
          code=${PIPESTATUS[0]}
          echo "NOTICE_EXIT:$code" | tee -a "$RUNNER_TEMP/notice.log"
          [ $code -eq 0 ] || exit $code'''

E2E_ANCHOR = '          test -f "$hmod" || { echo "::error::package build produced no $hmod"; exit 1; }'
E2E_STEP = '''          python3 "$PWD/tools/notice.py" --recorded "$PWD/tools/notice-entries.json" \\
            --expect-recorded "$hmod" \\
            | tee "$RUNNER_TEMP/notice-e2e.log"
          code=${PIPESTATUS[0]}
          echo "NOTICE_EXIT:$code" | tee -a "$RUNNER_TEMP/notice-e2e.log"
          [ $code -eq 0 ] || exit $code'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("workflow", type=Path)
    parser.add_argument("--check", action="store_true",
                        help="exit 1 when the notice step is absent (no write)")
    args = parser.parse_args()
    text = args.workflow.read_text()
    if MARKER in text:
        print(f"{args.workflow}: the notice step is present")
        return 0
    if args.check:
        print(f"{args.workflow}: the notice step is absent")
        return 1
    for anchor, step in ((LADDER_ANCHOR, LADDER_STEP), (E2E_ANCHOR, E2E_STEP)):
        if text.count(anchor) != 1:
            raise SystemExit(f"{args.workflow}: anchor not found exactly once: {anchor[:60]}...")
        text = text.replace(anchor, anchor + "\n" + step)
    args.workflow.write_text(text)
    print(f"{args.workflow}: notice step inserted after both package builds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
