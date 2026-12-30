# A733 DDR references

[Overview](../README.md) · [中文](README.zh-CN.md) · [Reproduction](../docs/en/replay.md)

## Where to look

| Source | Scope |
| --- | --- |
| Rayson [RS1G32LO5D2FDB-31BT](https://www.szrayson.com/product_23/137.html) · [Rev. 1.1 PDF](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) | See pp. 4–8 for power and ball assignments, 11–13 for organization and refresh, and 14–17 for MRs. Check the exact suffix and resolve the MR8 and R10 discrepancies in the [part review](../docs/en/rayson.md). |
| [Allwinner V881 · DDR IP](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-basics/) | Controller, PHY and DFI responsibilities. |
| [V881 · DRAM parameters](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/en/hardware/dram/ddr-param/) | Training, termination and drive. For A733, verify `para1`, `dram_zq`, `dram_odt_en` and TPR encodings against its own library. |
| [V881 · New DRAM](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-new-bringup/) · [Basic settings](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/basic-ddr-param/) | Low-frequency evaluation, tuning and stress tests. The examples target different devices. |
| [AW2501 · Makefile.local](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79) · [boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73) | Compare the regular packaging target with the conditional nboot path and [actual call sites](../analysis/bsp_boot0/entry_evidence.txt). |
| [Cubie A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L261) · [perf1](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/perf1/sys_config.fex) · [pro3](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex) | Seven LPDDR5 groups. A7A group 7 is the reference for the candidate. See the [matrix](../docs/evidence/matrix.csv). |
| [A733 hardware guide](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram) · [A7A v1.10 schematic](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4) · [PMIC driver](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117) | [Rails, regulator codes and firmware](../docs/en/power-and-training.md#power). Pin voltages and MR13 writes require hardware traces. |
| [Synopsys PHY training](https://www.synopsys.com/articles/firmware-based-training-ddr-ip.html) · [ARC PMU v2](https://lore-kernel.gnuweeb.org/u-boot/20261212222452.2930528-1-alastair%40d-silva.org/) | [Algorithms and host behavior](../docs/en/power-and-training.md#community) · [156 addresses](../docs/evidence/tpr6.csv). Board results are from the patch author. |
| [A733 driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c) · [tables](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h) · [PMU ABI](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h) | Community host and PMU work at different revisions. Use these to interpret tables and messages. Upstream status is revision-specific. |
| [Bootparam](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111) · [MMC](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141) | [SD handoff and PMU comparison](../docs/en/pmu-and-bootparam.md) |
| [V0.6036 · ddr.bin](../../u-boot/awbin/a733/ddr.bin) · [dlan17](https://github.com/radxa-pkg/u-boot-dlan17/blob/b0091d2f63b8bc867a639d72862de253458de5ff/awbin/a733/ddr.bin) | The repository image matches the dlan17 digest. The two ARM objects used for replay are V0.601 and V0.6035. |
| [DDR54](ddr54.md) · [DDRC](../analysis/bsp_boot0/ddrc_crosswalk.csv) · [PHY](../analysis/lp5_phy.csv) | Locations in a related IP package, observed accesses and limits. The comparison cites source locations. Vendor IP is excluded. |

## Obtain identical inputs

[inputs.csv](inputs.csv) records paths, byte counts, full SHA-256 digests and URLs. Third-party files stay at their original sources under the respective terms. The fetcher writes only to the ignored `DDR/.inputs/` directory. Run the desired commands from `DDR/`.

```sh
python -B docs/tools/fetch.py manual
python -B docs/tools/fetch.py replay
python -B docs/tools/fetch.py history
python -B docs/tools/fetch.py handoff
```

`manual` fetches only the PDF. `replay` fetches only V0.601. `history` fetches the original 12 inputs including V0.601. `handoff` fetches 12 source files and reuses four original inputs for the [two-start experiment](../docs/en/replay.md#handoff). The manual is optional. Existing files are checked in place. Append `--check` for offline verification. If the vendor revises the manual, record the new hash and review the differences.

The Rayson PDF has 2,443,228 bytes and SHA-256 `ecc8f74592a197ded838fb0cc4a0db7c2aa07499cf8b89ae8833461fb10e2de0`.

## Revision index

These are the original tree aliases. The [full manifest](sources.csv) pins submodules independently.

| Tree alias | Revision |
| --- | --- |
| `bsp/u-boot-aw2501` | [`8c9fcff14d80`](https://github.com/radxa-pkg/u-boot-aw2501/tree/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae) |
| `bsp/u-boot-aw2501/device-a733` | [`6d911d1582dc`](https://github.com/radxa/allwinner-device/tree/6d911d1582dcccdb5a4c38be8d3c1ee851019795) |
| `bsp/u-boot-aw2501/dramlib` | [`35e84c835b26`](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/tree/35e84c835b26f8d933e50299869657365e996363) |
| `bsp/u-boot-aw2501/spl-pub` | [`8f30b7df8531`](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/tree/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8) |
| `bsp/u-boot-aw2501/src` | [`4c7078cfdf7f`](https://github.com/radxa/u-boot/tree/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489) |
| `radxa/u-boot-dlan17` | [`b0091d2f63b8`](https://github.com/radxa-pkg/u-boot-dlan17/tree/b0091d2f63b8bc867a639d72862de253458de5ff) |
| `radxa/u-boot-dlan17/src` | [`7358ae9f6c72`](https://github.com/radxa/u-boot/tree/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa) |
| `radxa/u-boot-dlan17/allwinner-dramlib` | [`b1c31a940733`](https://github.com/radxa/allwinner-dramlib/tree/b1c31a940733da15a127be74dc9cb90bdd01a516) |
| `upstream/u-boot-a733` | [`32a54a0203d7`](https://github.com/InfernoEmbedded/u-boot/tree/32a54a0203d7ce45338cd9d76602633a5b3eec5b) |
| `upstream/u-boot-pmu` | [`57c2d3202c9d`](https://github.com/InfernoEmbedded/u-boot/tree/57c2d3202c9d476c8f70ed2820b7d8d576b97651) |
| `upstream/u-boot-lpddr4` | [`f41438a553e2`](https://github.com/InfernoEmbedded/u-boot/tree/f41438a553e2a707dcc14b8e1247917171f75871) |
| `mainline/u-boot` | [`af98660d5964`](https://github.com/u-boot/u-boot/tree/af98660d5964864feb70e7a7b5d963725e11c1fd) |
