# Working in fes-distribution

The shared rulebook is
[AGENTS.md in fes-system/fes](https://github.com/fes-system/fes/blob/main/AGENTS.md#pr-workflow-lanes-merge-gate-review-stacks-hil-ops):
lanes, merge gate, review, stacks and merge authority. It applies here, with
the differences below. PRs go into `main`.

## Handing a PR to Lander

Finish the `@codex review` cycle, mark the PR ready, add `lane:lander`, and
comment what was checked and what is left. `lane:deano` keeps Lander off a PR.

## Merge gate here

- **CI:** `Distribution check` is green on the exact head.
- **HIL:** N/A on the PR. The nightly qualifies every pinned core on a kit.
- **Fes pin** (`config/fes.toml`): a fes `main` commit that fes's nightly has
  run. The PR links that nightly.
- **Core pin** (`config/cores.toml`): a commit on the fork's `fes` branch, or
  on the family repository's `main`.

## What a merge does

The next nightly builds what `main` pins and publishes it to the nightly
catalog. So a PR that shows a core to users (`release_scope` from `held-back`
to `v1` or `v2`) links Deano's OK. A merge never promotes to stable: that is
a separate step and needs Deano's OK each time.
