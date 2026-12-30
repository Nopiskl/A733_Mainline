# A733 LPDDR5 initialization

[English explanation](docs/en/README.md) · [中文正文](docs/README.md) · [Source revisions and datasheets](references/README.md)

Radxa’s standard AW2501 SD build updates a prebuilt Boot0 with board parameters. The embedded V0.601 library uses those parameters to configure the controller, load the PHY and start training. BSP U-Boot can preserve 72 PHY codes and eight mode-register readbacks for the next boot.

The [English article](docs/en/README.md) follows those values from Boot0 through training to storage. The [Chinese articles](docs/README.md) include the [complete LPDDR5 parameter table](docs/04-fex.md), [C control flow](docs/03-init.md), [community U-Boot implementation](docs/06-community.md), [two-boot trace](docs/07-training.md), [PMU comparison](docs/08-pmu.md) and [regulator mapping](docs/09-power.md).

The ARM experiments use simulated hardware responses. The [ddr.bin](../u-boot/awbin/a733/ddr.bin) elsewhere in this repository matches the V0.6036 sample, which interprets some fields differently.

[Experimental data](analysis/README.md) · [Archived studies and Rayson assessment](docs/archive/README.md)
