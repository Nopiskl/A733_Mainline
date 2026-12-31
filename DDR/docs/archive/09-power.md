[目录](../zh-CN/README.md) · [32 个字段](10-parameters.md) · [讨论问答](12-discussion.md) · [English](en/power-and-training.md)

# 09 PRO3 与 Cubie A7A 的 LPDDR5 供电和固件版本

**在普通 SD Boot0 的 V0.601 中，当 `type=9` 且 `TPR3[20]=0` 时，TPR0 控制前两路一起选档，TPR3 的 `[15:8]` 控制第三路。** 把 A7A 的 `0x3800` 改成 Rayson 候选的 `0x3200`，DCDC6 请求从 560 变为 500 mV。ELDO1 仍请求 1080 mV，按这份 PMIC 驱动编码对应 1075 mV。图纸上的 VDD2L 标称 900 mV，差异仍在。

本章合并了早期 008～012 的电源、选组、发行镜像和驱动实验。**标称值、函数请求、寄存器设定、引脚实测**是四种证据。本章没有板上波形。除标明单位外，电压均以 mV 表示。不同镜像的数值仅用于对照，不能据此选取新板的工作电压。

<a id="rails"></a>

## 1. 先沿供电网络找到颗粒

对照 [A7A V1.10 原理图第 4～6 页](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4)、[全志 A733 硬件设计指南的电源与 DRAM 章节](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram)和 PRO3 图纸摘录（`A733_PRO3_AXP318_LPDDR5_32X1`，LPDDR5 页 9/22，2024-09-27）。以下接法限定在这两份图纸的 LPDDR5 装配，PRO3 原图未随仓库分发。

```text
DCDC7 ── VCC-DRAM ────────────────── VDD2H 和 SoC VCC-DRAM
     └── RP20 未装，通往 VCC-VDDQ 的支路断开
ELDO1 ── RP198 ── VCC09-VDD2L ────── VDD2L
DCDC6 ── VCC-DRAML ───────────────── SoC DDR I/O
     └── RP15 ─── VCC-VDDQ ───────── VDDQ
CLDO1 ── VDD18-LPDDR ─────────────── VDD1
CLDO3 ── VDD18-DRAM ──────────────── SoC 1.8 V
```

**VCC-DRAML 和 VCC09-VDD2L 接到不同负载。** RP198 是低阻串联件，不能把 ELDO1 的 1075 mV 稳压成 900 mV。RP15 让 DCDC6 的改动同时影响控制器和颗粒的 I/O。两路 1.8 V 不在本次三条调压调用之内。

<a id="images"></a>

## 2. 同一份 PRO3 表为什么有两种结果？

用 [PRO3 主组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex#L118-L150)直接喂给两份 SD 模板的初始化入口。此组 `type=9`、`clk=2400`、`mr13=0`、`tpr0=0x4040`、`tpr3=0x3800`、`tpr13=0x65`。图纸和各次回放对照如下。箭头表示 **函数请求 → 寄存器设定**。

| 来源和输入 | DCDC7 / VDD2H | ELDO1 / VDD2L | DCDC6 / VDDQ 与 DRAML |
| --- | ---: | ---: | ---: |
| 图纸标称 | 1050 | 900 | 500 |
| PRO3 主组，普通 SD V0.601 | 1080 → 1080 | **1080 → 1075** | 560 → 560 |
| PRO3 主组，专用 SD LPDDR5-V0.12 | 1050 → 1050 | **900 → 900** | 560 → 560 |
| A7A R6 第 2 组，V0.601 | 1080 → 1080 | **1080 → 1075** | 560 → 560 |
| A7A R9 第 2 组，V0.6036 | 1120 → 1120 | **1120 → 1100** | 560 → 560 |

只保留 LPDDR5、`TPR3[20]=0` 的已观察路径，等效逻辑如下。省略初始化顺序和错误处理。

```python
q = ((tpr3 >> 8) & 0xff) * 10 or 500
if version == "LPDDR5-V0.12":
    high, low = 1050, 900
elif version in ("V0.601", "V0.6036"):
    v = 1080
    if version == "V0.6036":
        v = ((tpr0 >> 20) & 0xff) * 10 or 1080
    high = low = 1200 if tpr0 & (1 << 16) else v
else:
    raise ValueError("Unverified version")

set_ddr_voltage_ext("dcdc7", high, 1)
set_ddr_voltage_ext("eldo1", low, 1)
set_ddr_voltage_ext("dcdc6", q, 1)
```

- **普通 V0.601** 读取 TPR0。`0x4040` 只有 bit 6、14 置位，清零并未改变 bit 16。模拟中改成 `0x14040` 才会同时请求 1200/1200。该字段不能单独选择 ELDO1 的 900 档。
- **专用 LPDDR5-V0.12** 在上述 PRO3 路径未读 TPR0。对两份 SD 镜像分别翻转 TPR0 的 32 个位，普通版只有 bit 16 改变请求，专用版始终给出 1050/900。模拟训练应答下两者都返回 8192 MiB，普通版启动四轮 PHY，专用版一轮。仅凭后缀或电压不能认定专用版适合替换普通版。
- **R9 的 V0.6036** 还读取 TPR0 的 `[27:20]`。`0x07004040` 取出 `0x70`，即 112 × 10 mV。改回 `0x4040` 后回到 1080/1080。相同高位改动在 R6 的 V0.601 上没有这个效果。勿套用另一个 ELF 版本 V0.6035 的结论。

<a id="pmic"></a>

## 3. 为什么请求与设定不一样？

[公开 PMIC 驱动的电压表](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117)和模板内执行的查表、整数除法可以交叉验证。以本例区间为限，驱动从 500 开始向下取整。

| 通道 | 寄存器、掩码 | 步进 | 普通 SD 的选择码 | 专用 SD 的选择码 |
| --- | --- | ---: | --- | --- |
| DCDC7 | `0x18 & 0x7f` | 10 | `0x3a` → 1080 | `0x37` → 1050 |
| ELDO1 | `0x3a & 0x3f` | 25 | `0x17` → 1075 | `0x10` → 900 |
| DCDC6 | `0x17 & 0x7f` | 10 | `0x06` → 560 | `0x06` → 560 |

`(1080 - 500) // 25 = 23`，故 ELDO1 的选择码为 `0x17`，设定为 `500 + 23 × 25 = 1075`。在 R6 回放中只替换 ELDO1 请求，1074 得到 1050，1075、1080、1099 都得到 1075，1100 得到 1100。900 可以精确编码。**步进解释了 5 mV 的差值。与标称值相差的 175 mV 主要来自库的请求策略。**

[PRO3 的 DTS](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/uboot-board.dts#L375-L400)使用 `axp8191` 和地址 `0x36`，PRO3 图纸标题写 AXP318，A733 指南使用 AXP318W。实际板号和 PMIC 版本需另核。表中编码取自上述 Boot0 代码。

### TPR3 改成 0x3200 解决什么？

A7A 第 2、7 组原值均为 `0x3800`。只改 `[15:8]` 后，`0x38 × 10 = 560` 变成 `0x32 × 10 = 500`。模拟 PMIC 的 DCDC6 选择码从 `0x06` 变为 `0x00`，该档仍使能，ELDO1 不变。清空这个字节也回退到 500。两组四轮训练前的消息都未随该改动变化，实物信号裕量仍可能变化。

[Rayson 候选](../../work/RS1G32LO5D2FDB-31BT.fex)参考其[手册第 4、5 页](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf#page=4)的 ODT 开启条件，显式选择 500。复现 A7A 时保留原值。换板先确认网表，`[19:16]` 还选数据映射，bit 20 切换整组稳压器。不能把一整个 TPR3 当成电压值。

<a id="vdd2l"></a>

## 4. VDD2L 可能配错了，为什么还能启动？

先查颗粒、模式和实际波形。以 [Rayson Rev.1.1](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) 的双电压条件为例，VDD2H 范围为 1010～1120，独立低压 VDD2L 范围为 870～970。若该条件适用且引脚实测 1075，就超过上限 105。另一种供电方式需要满足 VDD2L 与 VDD2H 同压的要求。**两路 PMIC 请求相同不能证明同压接法或模式成立。** 这里没有把 Rayson 规格套到 A7A 实装料上。

[SK hynix 的另一份 LPDDR5 规格表 377](https://14469692.s21i.faiusr.com/61/ABUIABA9GAAgvfbMqgYo4PLX6wU.pdf#page=504)给出的 VDDQ Range 1 为 470～570，560 距该例上限只有 10。还要核实 SoC 侧 I/O 限制、稳压误差和瞬态。[A733 数据手册 V0.93 表 5-2](https://dl.radxa.com/cubie/a7a/docs/hw/datasheet/A733_Datasheet_V0.93.pdf)的 LPDDR5 I/O 上下限仍为 TBD。

PRO3 主组和 A7A 第 2 组的四轮训练前消息均有 `MR13=0x00`、`MR19=0x10`。按 [JESD209-5C 表 89、103 及 7.7.1.1.1](https://studylib.net/doc/28318785/jedec-jesd209-5c%EF%BC%9A2023-low-power-double-data-rate-5-lpddr5-) 可作如下判断。

| 位 | 消息中的含义 | 还缺什么 |
| --- | --- | --- |
| MR13[7] = 0 | 双电压配置 | 实际发出的 MR13 写命令。LPDDR5 MR13 只写，普通 MRR 无法确认 |
| MR19[1:0] = 00 | 高速工作点，参与核心动态调压的电路使用 VDD2H | 低频、变频和进入正常运行后的 MR19 写命令 |
| MR19[3:2] = 00 | 0.5 V I/O 档 | 颗粒和 SoC 端的 VDDQ 实测波形 |

只把 MR13 输入改成 `0x80`，消息改变，MR19 和两路请求不变。控制器切频与颗粒内部电源切换（DVFSC）可以分开。若实际工作中始终使用 VDD2H，启动短测可能未暴露 VDD2L 配置问题。这是待验证的解释，无法据此认定颗粒会把 1075 自动稳压到 900，也无法确认厂商动机。

[Radxa 社区记录](https://forum.radxa.com/t/cubie-a7a-v1-10-which-lpddr5-part-is-used-and-why-is-eldo1-vdd2l-at-1-075-v/31924)报告 Linux 显示 1.075 V。[R6 串口](https://github.com/radxa-build/radxa-a733/issues/23)显示一次训练和短测通过。两条记录没有提供同一次冷启动的引脚波形和 MRW。下一步应在已验证的参考板上同步记录 PMIC 写入、RP198 颗粒侧、VDD2H、VDDQ 和 MR13/19 命令，覆盖训练、切频和系统接管。避免仅按图纸标称值在运行中强制降压。

<a id="radxa"></a>

## 5. A7A 用 LPDDR5，为什么 FEX 又包含 LPDDR4？

[Radxa A7A](https://docs.radxa.com/en/cubie/a7a/hardware-use/hardware-info) 使用 LPDDR5。[A7A 表第 10 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L296)的注释指向 [A7Z](https://docs.radxa.com/cubie/a7z/hardware-use/hardware-info)，32 项和 [A7Z 主组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7z/sys_config.fex#L121)逐一相同。普通 V0.601 同时含两套协议路径。

按 [A7A 图纸第 6 页](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=6)的选料电阻模拟 R6 的 `select_mode=3`，无有效缓存时得到下表。装料名称来自 FEX 注释。ADC 数字表示识别电阻分压。

| PH16 | ADC1 模拟输入 | 组号 | 参考装料 | type |
| --- | ---: | ---: | --- | ---: |
| 低 | 163 | 0 | CXMT 4 GB | 9 |
| 低 | 382 | 1 | CXMT 6 GB | 9 |
| 低 | 608 | 2 | CXMT 8 GB | 9 |
| 低 | 811 | 3 | CXMT 12 GB | 9 |
| 低 | 1800 | 7 | SK hynix 4 GB | 9 |
| 高 | 608 | 10 | A7Z，LPDDR4 系列 | 8 |

[公开 A7Z 日志](https://github.com/radxa-build/radxa-a733/issues/16)显示第 10 组、V0.601、类型 8，无法仅用 8 区分 4 和 4X。[A7A R6 的 8 GB 日志](https://github.com/radxa-build/radxa-a733/issues/23)则为第 2 组、类型 9，训练频点依次 1200、800、400、1800 MHz。实际启动要再查 [Bootparam 是否覆盖选组](../zh-CN/02-boot0.md)。

<a id="evidence"></a>

## 6. 如何区分发行镜像和模板？

[Radxa 下载页](https://docs.radxa.com/cubie/a7a/download)的 [R6 CLI](https://github.com/radxa-build/radxa-a733/releases/download/rsdk-r6/radxa-a733_bullseye_cli_r6.output_512.img.xz)、[R6 KDE](https://github.com/radxa-build/radxa-a733/releases/download/rsdk-r6/radxa-a733_bullseye_kde_r6.output_512.img.xz) 与 [R9 KDE](https://github.com/radxa-build/radxa-a733/releases/download/rsdk-r9/radxa-a733_trixie_kde_r9.output_512.img.xz) 取样记录如下。解压镜像前 3 MiB，在 `0x20000` 按 `eGON.BT0` 头内长度取启动块。三个启动块通过头部校验。下列哈希仅适用于指定切片。

| 数据 | 字节数 | SHA-256 |
| --- | ---: | --- |
| R6 CLI / KDE 启动块 | 245760 | `baac200e38b371aa6520a5c01aa7e7b7be307652d8db1bec6c158e7f351d9f91` |
| R9 KDE 启动块 | 303104 | `335d75f3814382f003a76e0865b6ecdfe182b6e9c1588e7d3b7f345fd39ea6ac` |
| R9 启动块内 `+0xc6c0` 的 [ddr.bin](../../../u-boot/awbin/a733/ddr.bin) | 232409 | `d89804f404f2eef6ef5b03d82a310ef0906c4db8ded760be221b131f5c813a05` |

R6 两个启动块相同，和[普通 SD 模板](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)相比仅头部 399 个字节不同，六组参数与 FEX 一致。R9 使用 U-Boot SPL 2026.04 内嵌的 V0.6036，第 2 组时钟改为 2040 MHz，TPR0 为 `0x07004040`。其设备树在 `ddr.bin+0x38040`，查看 `/dram` 和 `/dram_select`。两版第 2、3 组的 clk、MR11、MR14、TPR0、TPR2 均有变化。

供电实验按文件偏移定位。普通 SD 模板 `0x2bdc → 0x4618`，专用 [LPDDR5 SD 模板](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1_lpddr5.bin) `0x5e94 → 0x3670`，两者加载基址 `0x47000`，R9 的 `ddr.bin` 为 `0x101e0 → 0x3890`。专用模板 SHA-256 为 `636cf2732544e408febad2e41d673e8cdfaceee65e8e5a34b1c16e4dd85258c8`。

**复现边界。** 上述发行镜像和 PMIC 编码来自独立的分析记录。实验用 Unicorn 替代串口、PMIC 探测和底层总线，执行原驱动直至寄存器写接口。普通模板的读写接口偏移为 `0x3f2a / 0x3f3e`，专用模板为 `0x3252 / 0x3266`。仓库的 [check.py](../tools/check.py) 只记录外部调压函数的请求。[training.py](../tools/training.py) 检查 LPDDR5 输入、回读和复用。两个脚本都没有重放本章的发行镜像或 PMIC 驱动。
