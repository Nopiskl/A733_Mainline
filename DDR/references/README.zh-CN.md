# A733 DDR 参考资料

[中文首页](../README.zh-CN.md) · [English](README.md) · [复现说明](../docs/archive/08-replay.md)

## 先按问题查资料

| 原始资料与对照 | 适用范围 |
| --- | --- |
| Rayson [RS1G32LO5D2FDB-31BT](https://www.szrayson.com/product_23/137.html) · [Rev. 1.1 PDF](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) | 第 4–8 页的电源与球位，第 11–13 页的组织与刷新，第 14–17 页的 MR。`-31BT` 与 `-23BT` 需分开，MR8 和 R10 冲突见[评审](../docs/archive/06-rayson.md)。 |
| [Allwinner V881 · DDR IP](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-basics/) | 控制器、PHY、DFI 的职责。 |
| [V881 · DRAM parameters](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/en/hardware/dram/ddr-param/) | 训练、端接与驱动。`para1`、`dram_zq`、`dram_odt_en` 和 TPR 编码需按 A733 另查。 |
| [V881 · New DRAM](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-new-bringup/) · [Basic settings](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/basic-ddr-param/) | 低频评估、调参、频点和压力测试流程。示例颗粒不同。 |
| [AW2501 · Makefile.local](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79) · [boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73) | 对照常规打包目标和公开 nboot 条件分支，结合[调用证据](../analysis/bsp_boot0/entry_evidence.txt)。 |
| [Cubie A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L261) · [perf1](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/perf1/sys_config.fex) · [pro3](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex) | 七组 LPDDR5 样本，候选对照为 A7A 第 7 组。另见[参数矩阵](../docs/evidence/matrix.csv)。 |
| [A733 hardware guide](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram) · [A7A v1.10 schematic](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4) · [PMIC driver](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117) | [图纸标称、驱动编码与 R6/R9 取样](../docs/zh-CN/09-power.md)。实际电压与 MR13 写入待测。 |
| [Synopsys PHY training](https://www.synopsys.com/articles/firmware-based-training-ddr-ip.html) · [ARC PMU v2](https://lore-kernel.gnuweeb.org/u-boot/20261212222452.2930528-1-alastair%40d-silva.org/) | [训练算法和位掩码](../docs/zh-CN/08-pmu.md) · [156 个地址对照](../docs/evidence/tpr6.csv)。板测结果限作者报告。 |
| [A733 driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c) · [tables](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h) · [PMU ABI](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h) | 社区主机与 PMU 来自不同提交。用来解读表和消息布局，不能据此认定已进入主线。 |
| [Bootparam](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111) · [MMC](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141) | [U-Boot 写回与恢复](../docs/zh-CN/07-training.md) · [PMU 消息比对](../docs/zh-CN/08-pmu.md) |
| [V0.6036 · ddr.bin](../../u-boot/awbin/a733/ddr.bin) · [dlan17](https://github.com/radxa-pkg/u-boot-dlan17/blob/b0091d2f63b8bc867a639d72862de253458de5ff/awbin/a733/ddr.bin) | 本仓库的镜像与 dlan17 参考输入哈希相同。`V0.601` 和 `V0.6035` 分别是本次回放的两份 ARM 库。 |
| [DDR54](ddr54.md) · [DDRC](../analysis/bsp_boot0/ddrc_crosswalk.csv) · [PHY](../analysis/lp5_phy.csv) | 同源 IP 的对照位置、访问记录与边界。保留文件名和参考行号，不收录商业 IP 原件。 |

## 取得完全相同的输入

[inputs.csv](inputs.csv) 为每个文件记录相对路径、字节数、完整 SHA-256 和下载地址。第三方文件保留在原始站点，使用时遵循其各自许可。下载脚本仅写入 `DDR/.inputs/`，该目录由 Git 忽略。请在 `DDR/` 下按需执行。

```sh
python -B docs/tools/fetch.py manual
python -B docs/tools/fetch.py replay
python -B docs/tools/fetch.py history
python -B docs/tools/fetch.py handoff
```

`manual` 只取手册，`replay` 只取 V0.601，`history` 取原有 12 个实验输入（包含 `replay`）。`handoff` 取 12 份新增源码及 4 份已有输入，用于[消息比对与两次启动实验](../docs/archive/08-replay.md#handoff)。手册可独立阅读，不影响回放。已存在文件只校验，添加 `--check` 可完全禁止下载。若源站更新手册，保留新旧版本的差异和新哈希。

Rayson 手册为 2,443,228 字节，SHA-256 为 `ecc8f74592a197ded838fb0cc4a0db7c2aa07499cf8b89ae8833461fb10e2de0`。

## 版本索引

下列名称对应分析时的目录别名。[完整提交清单](sources.csv) 同时标记各子模块的独立版本。

| 目录别名 | 固定提交 |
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
