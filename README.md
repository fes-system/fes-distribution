# FES distribution

What ships ([fes ADR 0015](https://github.com/fes-system/fes/blob/main/docs/adr/0015-fes-is-a-leaf-distribution-repository.md)).
This repository pins one fes commit, every native core family and every
MiSTer port, and holds the official catalog spec. Its nightly builds and
qualifies the pinned cores and publishes release selections. It depends on
fes and on every core; nothing depends on it.

| File | What it pins or holds | Changed by |
| --- | --- | --- |
| `config/fes.toml` | the fes commit (kit software, OS images, fes-built cores, the scripts the farm runs) | reviewed PR |
| `config/cores.toml` | MiSTer port forks and native family repositories, each at one commit | pin PRs, opened by each core repository's pin workflow |
| `config/catalog-v2/` | the official catalog spec and family icons | reviewed PR |

## How it runs

The workflows check out fes at the pinned commit and run fes's own scripts
there with `FES_DISTRIBUTION` naming this checkout. fes reads
`config/cores.toml` and the catalog spec from it and has none of its own.

- **check** (every PR and push): the fes pin is on fes main; the pins pass
  `scripts/cores.py check` (fetched only when `config/cores.toml` changes);
  the catalog spec passes fes's spec parser.
- **nightly**: finds fes's own nightly run at the pinned commit (fpga
  simulations, FPGA producers, PC/XT COM), runs the pinned native families'
  simulations on their assembled trees, then qualifies on the farm runner
  (`scripts/nightly_qualification.py`) and publishes release selections.

The fes pin must be a fes main commit that fes's nightly has run.

## Licence

Data and workflows in this repository are under the same licence as fes.
Each core keeps its own licence in its own repository.
