# Allwinner A733 DDR bring-up

**English** · [简体中文](README.zh-CN.md) · [Engineering guide](docs/en/README.md) · [References](references/README.md)

This directory follows **AW2501 Boot0 and libdram V0.601** from parameter selection to controller programming, PHY training requests and the capacity check. It includes a single-frequency LPDDR5 candidate for **Rayson RS1G32LO5D2FDB-31BT** and the experiments behind it.

**Current status — offline ARM replay only.** The candidate requests 3600 MT/s on two x16 channels with one rank each. The 4096 MiB result depends on simulated hardware and PMU responses. Before power-on, verify the exact device, R10, rail routing, power sequence, ZQ and byte mapping. No board qualification or flashable image is included.

| Task | Start here |
| --- | --- |
| Identify which code runs and which parameter group wins | [Boot0 and the ARM path](docs/en/README.md) · [Boot0 experiments](analysis/bsp_boot0/parameter_source.csv) |
| Review the 32 inputs, electrical assumptions and validation plan | [Rayson review](docs/en/rayson.md) · [Parameter matrix](docs/evidence/matrix.csv) |
| Inspect the candidate | [FEX with Chinese comments](work/RS1G32LO5D2FDB-31BT.fex) · [Values only](work/RS1G32LO5D2FDB-31BT-no-comments.fex) |
| Repeat the experiments | [Reproduction guide](docs/en/replay.md) · [Public inputs](references/inputs.csv) · [Record a new run](docs/en/experiment-template.md) |
| Trace an observation back to a source | [Source index](references/README.md) · [Register locations](references/ddr54.md) · [Detailed Chinese chapters](docs/README.md) |

## Quick check

From the repository root, use Python 3.12. This check needs only the standard library and the tracked files.

```sh
cd DDR
python -B docs/tools/check.py
```

The default check parses both FEX files and compares them with the saved seven-group matrix. To re-read the upstream configurations, run the [full regression](docs/en/replay.md). It reconstructs 33 reports and compares six evidence tables in total with `--sweep --history`.

The [existing U-Boot image](../u-boot/awbin/a733/ddr.bin) matches the V0.6036 reference. Keep it separate from the V0.601 object used for this candidate. All work in this directory is independent of the boot build.
