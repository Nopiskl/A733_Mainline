# A733 LPDDR5 initialization

[Full English documentation](docs/README.md) · [简体中文](README.zh-CN.md) · [Sources and datasheets](references/README.md)

How does a board configuration become working memory on the Allwinner A733? The Radxa Cubie A7A and Allwinner PRO3 examples follow 32 configuration words through Boot0, the DDR controller and the PHY. BSP U-Boot can preserve 72 PHY codes and eight mode-register readbacks for the next boot.

The main example uses the **standard AW2501 SD Boot0 and libdram V0.601**. The [ddr.bin in this repository](../u-boot/awbin/a733/ddr.bin) matches the V0.6036 sample. Some fields, including voltage selection, have different meanings there.

## Chapters

| | English | 简体中文 |
| --- | --- | --- |
| 01 | [Finding libdram in Boot0 and setting up the replay](docs/01-context.md) | [逆向环境与函数定位](docs/zh-CN/01-context.md) |
| 02 | [Radxa packaging, nboot and parameter selection](docs/02-boot0.md) | [Boot0 打包、调用与选参](docs/zh-CN/02-boot0.md) |
| 03 | [Inside init_DRAM, from clocks to the memory check](docs/03-init.md) | [init_DRAM 的执行过程](docs/zh-CN/03-init.md) |
| 04 | [All 32 LPDDR5 fields in sys_config.fex](docs/04-fex.md) | [LPDDR5 的 32 项参数表](docs/zh-CN/04-fex.md) |
| 05 | [MR and TPR overrides, defaults and saved inputs](docs/05-mr-tpr.md) | [MR、TPR 的覆盖和生效条件](docs/zh-CN/05-mr-tpr.md) |
| 06 | [Community U-Boot tables and the ARM to ARC handoff](docs/06-community.md) | [社区 U-Boot 静态表与固件装载](docs/zh-CN/06-community.md) |
| 07 | [PHY training, BSP U-Boot writeback and reuse](docs/07-training.md) | [训练结果的写回与复用](docs/zh-CN/07-training.md) |
| 08 | [Vendor and community PMU compatibility](docs/08-pmu.md) | [原厂与社区 PMU 对照](docs/zh-CN/08-pmu.md) |
| 09 | [PRO3 and A7A regulator settings and board wiring](docs/09-power.md) | [供电配置和原理图](docs/zh-CN/09-power.md) |

## Evidence and scope

The [ARM replay](docs/01-context.md) executes the original host instructions with simulated peripheral responses. It shows what the host does with a given result. Establishing actual training margins or pin voltages requires hardware measurements.

The [controller comparison](analysis/README.md) and [Boot0 analysis](analysis/bsp_boot0/README.md) link to the underlying traces. See the [parameter matrix](docs/evidence/matrix.csv) for the board profiles, the [Rayson part review](docs/archive/en/rayson.md) for the candidate configuration, and the [archive](docs/archive/README.md) for earlier studies.
