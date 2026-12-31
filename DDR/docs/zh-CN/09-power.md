# 09　从 dram_tpr0 和 dram_tpr3 追到 PRO3、A7A 的每一路 DDR 供电

[English](../09-power.md) · [中文目录](README.md)

PRO3 的图纸把 VDD2L 标成 0.9 V，普通 SD Boot0 却向 ELDO1 请求 1.08 V，驱动最后给出的设定值又是 1.075 V。这里有两个不同的问题。**前面的 180 mV 差异在 libdram 选电压时已经产生，后面的 5 mV 差异才是 PMIC 档位造成的。**

还有一个看起来很自然的猜测。既然 `dram_tpr3=0x3800` 能改电压，把它改成 `0x3200` 能否把 ELDO1 也拉回 0.9 V？沿着代码和原理图走一遍，就能知道改动实际到了哪根线上。

## 从 PRO3 的四个参数开始

[PRO3 主组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex#L118-L150)和 [A7A 第 2 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192)这几个输入相同。

```ini
dram_type = 9
dram_mr13 = 0x00
dram_tpr0 = 0x4040
dram_tpr3 = 0x3800
```

沿普通 SD Boot0 的 `0x170c6` 跳到 `init_DRAM`，在文件偏移 `0x2c44` 又看到一次 `bl`，目标是 `0x4618`。它与 ELF 中的 [dram_vol_set](../../analysis/aw601_branches.csv) 对应。下面用相对这个函数入口的偏移，把反汇编与参数表放在一起看。

| 函数内位置 | 指令做了什么 | 怎样认出它对应哪个配置 |
| --- | --- | --- |
| `+0x02…0x0a` | 从 `r0+4` 取字，和 8、9 比较，等于 9 跳到 `+0x90` | 入口 `r0` 指向参数，第二个字正是 `dram_type`。因此分析 LPDDR5 从 `+0x90` 继续 |
| `+0x90…0x9e` | 从 `+0x64` 取字，用 `ubfx …,#8,#8` 截 8 位，乘 10，结果为零时装入 500 | `0x64 / 4 = 25`，对应 TPR3。`0x38` 是十进制 56，第三路请求为 560 mV |
| `+0x9a`、`+0xaa` | 从 `+0x58` 取另一个字，只保留 `0x10000` | `0x58 / 4 = 22`，对应 TPR0 的 bit 16 |
| `+0xa2`、`+0xae` | 对 TPR3 测试 `0x100000` 并按零标志跳转 | bit 20 选用哪组通道。中间提取 TPR0 的 `and.w` 没有更新条件标志 |
| `+0xe6`、`+0x108`、`+0x116` | 普通组中再检查 TPR0，当前分支两次把 1080 装入 `r1` | 前两路请求由同一个位决定，切换该位就一起变为 1200 |

只凭常数还叫不出稳压器的名称。继续追踪 `r0`，可见它从文字池装入字符串地址。ELF 的 `.rodata.str1.1` 中，`+0x6b` 指向 `dcdc7`，`+0x65` 指向 `eldo1`，`+0x71` 指向 `dcdc6`。`r1` 是毫伏数，`r2` 为 1，代表使能。另一分支用到 `+0x5f` 的 `dcdc8` 和 `+0x77` 的 `eldo2`。这些名称与[调用点重定位记录](../../analysis/aw601_refs.csv)合起来，才把寄存器中的数字落实到具体 PMIC 输出。

## 为什么看上去只有两个电源分支？

把上面 `type=9` 的代码还原成 C，原来分散在好几个跳转里的共用尾部可以合并成三次顺序调用。

```c
unsigned dram_vol_set_lp5(const dram_para_t *p)
{
    bool alternate = (p->dram_tpr3 & BIT(20)) != 0;
    unsigned pair_mv = (p->dram_tpr0 & BIT(16)) ? 1200 : 1080;
    unsigned io_mv = ((p->dram_tpr3 >> 8) & 0xff) * 10;
    if (io_mv == 0)
        io_mv = 500;

    int rc = set_ddr_voltage_ext(alternate ? "dcdc8" : "dcdc7", pair_mv, 1);
    rc += set_ddr_voltage_ext(alternate ? "eldo2" : "eldo1", pair_mv, 1);
    rc += set_ddr_voltage_ext(alternate ? "eldo1" : "dcdc6", io_mv, 1);
    return rc == 0 ? io_mv : 0;
}
```

这里有三种不同的“两个”，各自对应不同层次。

**第一，函数入口只有两个协议分支。** 类型 8 和类型 9 各用自己的供电逻辑。类型 8 会取 TPR3 的低字节并检查 bit 21。LPDDR5 从另一处开始，取第二个字节并多处理一条输出。用类型 8 的字段定义去解释 `0x3800` 就会对错位置。

**第二，LPDDR5 只有两套通道组合。** `TPR3[20]` 只有一位。为零时依次是 DCDC7、ELDO1、DCDC6，为一时换成 DCDC8、ELDO2、ELDO1。连 ELDO1 在两组里的位置都不同。软件根据预设接法选择一整组通道，板上的铜线和装配决定它们具体通向哪里。PRO3 和 A7A 的图纸支持第一组映射，第二组适配哪块实板，单靠这段代码无法确定。

**第三，三次调压只有两个独立的数值。** 前两路复用 `pair_mv`，第三路单用 `io_mv`。这就是为什么 TPR0 能同时改变两路，却无法单独给 ELDO1 填 900。两套通道组合可以适应不同板级接法，固定档也能缩小需要由参数表描述的范围。至于 V0.601 为什么把两个不同标称的核心电源绑到同一个档位，公开代码只给出了实现，没有解释设计动机。

## 这些名称在实际原理图上接到哪里？

以下按 PRO3 的 `A733_PRO3_AXP318_LPDDR5_32X1` 电源页和 2024-09-27 的第 9/22 页追到 UD1B，并对照 [A7A v1.10 电源页](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4)和[颗粒页](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=5)。取图中 LPDDR5 的装配关系。

| PMIC 输出 | 经过的网络、装配件 | 最终负载 | 图纸标称 |
| --- | --- | --- | ---: |
| DCDC7 | `VCC-DRAM`，通往 VDDQ 的 RP20 未装 | 颗粒 VDD2H 和 SoC VCC-DRAM | 1050 mV |
| ELDO1 | RP198 到 `VCC09-VDD2L` | 颗粒 VDD2L | 900 mV |
| DCDC6 | 直接到 `VCC-DRAML`，另经 RP15 到 `VCC-VDDQ` | SoC DDR I/O 和颗粒 VDDQ | 500 mV |
| CLDO1 | `VDD18-LPDDR` | 颗粒 VDD1 | 1800 mV |
| CLDO3 | `VDD18-DRAM` | SoC 的 DDR 1.8 V 电源 | 1800 mV |

PRO3 的 RP198、RP15 标为 0.01 Ω，A7A 图上为 0 Ω。它们是低阻连接件。RP198 无法把 1075 mV 稳成 900 mV。**VCC-DRAML 和 VCC09-VDD2L 虽然名字都带 L，却没有接到同一条电源上。**

为什么最后两路没有出现在 `dram_vol_set` 中？[全志 A733 硬件设计指南的上电时序和 DRAM 表 2-1](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram)给出了时间顺序。SoC 的 `VDD18-DRAM` 在 STEP1，颗粒的 `VDD18-LPDDR` 在 STEP3，复位在这些电源稳定后释放。Boot0 随后才控制 DDR 的其余供电。这样就能解释为什么原理图上有五个相关输出，这个函数里只调三路。图纸要求的电源顺序也不能直接当作实测上升波形。

## 从 1080 mV 的请求继续追到选择码

在 ELF 回放里，`set_ddr_voltage_ext` 是外部函数，停在那里只能看到请求值。继续执行普通 SD 裸镜像，才看得到函数内部的查表和取整过程。这里沿文件偏移 `0x165dc` 进入电压接口，在 `0x16610` 附近跟进通道查表，在 `0x3f2a / 0x3f3e` 处截获底层读写。[普通 SD 回放](../tools/power.py)把探测结果设为驱动内部分派值 14，在地址 `0x36` 上模拟 PMIC 寄存器读写，保留镜像里的电压计算，再同 [AXP8191 驱动表](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117)核对。

### 看到 `eldo1` 这个字符串，怎么知道会写 `0x3a`？

在裸镜像里搜 `eldo1` 会遇到两类数据。一处是前面 `dram_vol_set` 传给函数的名字。另一处的前后是 `dcdc1`、`dcdc2` 等一长串同类记录。要知道第二处是不是驱动真正在查的表，可以从 `0x165dc` 继续单步。

第一道判断在 `0x165e0`。代码把运行地址 `0x83ac0` 里的值同 14 比较，相等才经 `0x167ec` 跳到 `0x16610`，否则返回 −1。这里的 14 是程序内部用于分派的数字。真正发总线请求时用的是 `0x36`。离线实验给前者放了一个已识别的值，因此这段记录只能说明探测已经成功时会发生什么。

然后就到了查表的循环。`0x16622` 把十进制 108 放进 `r9`。紧接着的 `mla r4, r9, r5, sl` 做了一次乘加，`r5` 从零开始，`sl` 指向 `0x81d48`，每次比较不匹配就走下一项，最多比较 36 次。用 C 写出本次查找的地址计算就很直观。

```c
for (unsigned i = 0; i < 36; ++i) {
    uint8_t *entry = (uint8_t *)0x81d48 + i * 0x6c;
    const char *name = (const char *)entry;
    if (strncmp(requested_name, name, strlen(name)) == 0)
        return entry;
}
return NULL;
```

这段 C 单独表示查找过程，原函数命中就继续设置。注意 `0x81d48` 是运行地址，打开文件要减去加载基址 `0x47000`。ELDO1 在从零开始的第 31 项，文件里就是 `0x3ad48 + 31 × 0x6c = 0x3ba5c`。下表把普通 SD 文件中这三项的内容按后面的读指令解释出来，电压数字已转成十进制 mV。

| 记录里从哪里取 | DCDC7，`0x3afd0` | ELDO1，`0x3ba5c` | DCDC6，`0x3af64` |
| --- | --- | --- | --- |
| `+0x10、+0x14` 的上下界 | 500 至 1840 | 500 至 1500 | 500 至 2760 |
| `+0x18、+0x1c` 选择寄存器和掩码 | `18 / 7f` | `3a / 3f` | `17 / 7f` |
| `+0x20、+0x24` 使能寄存器和位号 | `10` 的 bit 6 | `22` 的 bit 6 | `10` 的 bit 5 |
| `+0x2c、+0x30、+0x34` 第一段的起点、上限、步进 | 500、1200、10 | 500、1500、25 | 500、1200、10 |

这些上下界是驱动能编码的范围，不能当成 LPDDR5 颗粒的工作范围。两个 DCDC 超过第一段时还要查后续区间，拿下面的第一段公式一路算到最大值会算错。

以 ELDO1 为例，`0x16662` 从当前记录的 `+0x18` 取到 `0x3a`，`0x16666` 调读函数。此时 `r0=0x36`，`r1=0x3a`，`r2` 指向栈上一个用来接收旧值的字节。中间在 `0x166bc` 调除法，`0x166e6` 再调写函数。写时 `r2` 已经变成要写的数值。最后还有 `0x16726` 和 `0x16750` 那一对读写，用于使能。这样就能把“调用一次 `set_ddr_voltage_ext`”和“总线上出现两次读、两次写”对上。

以本次用到的电压区间为限，电压选择字段等效于下面的读改写。使能位由驱动另行处理。

```c
unsigned encode_range(unsigned mv, unsigned step_mv,
                      unsigned old_value, unsigned mask)
{
    unsigned code = (mv - 500) / step_mv;
    return (old_value & ~mask) | (code & mask);
}
```

| 通道 | 请求 | 电压寄存器、掩码 | 这段的步进 | 选择码 | 按码换算的设定 |
| --- | ---: | --- | ---: | --- | ---: |
| DCDC7 | 1080 mV | `0x18`、`0x7f` | 10 mV | `0x3a` | 1080 mV |
| ELDO1 | 1080 mV | `0x3a`、`0x3f` | 25 mV | `0x17` | **1075 mV** |
| DCDC6 | 560 mV | `0x17`、`0x7f` | 10 mV | `0x06` | 560 mV |

[完整的 33 次通道调用和寄存器写值](../evidence/lp5-voltage.csv)还保留了使能操作。以模拟寄存器全零为起点，DCDC7 先将 `0x10` 写成 `0x40`，ELDO1 将 `0x22` 写成 `0x40`，DCDC6 再把 `0x10` 从 `0x40` 改为 `0x60`。后一次读改写保留了 DCDC7 的使能位。这也说明 DCDC6 的电压选择码即使是 0，也可以处于开启状态。实板初始寄存器值可能不同。

还有个容易在总线记录里看混的巧合。`0x3a` 既是给 DCDC7 编出的**数据**，又是下一笔 ELDO1 的**寄存器号**。`0x17` 也是如此，它先是 ELDO1 的数据，随后又成了 DCDC6 的寄存器号。把[原记录](../evidence/lp5-voltage.csv)的寄存器和数据两列并排读，三笔调压依次是 `[18] ← 3a`、`[3a] ← 17`、`[17] ← 06`。

寄存器里还有其他位，不能要求每次读出的整个字节都和这个例子一样。把模拟器里每个寄存器的旧值从 `0x00` 换成 `0xff`，这三笔数据就会变成 `ba、d7、86`。比如 `d7 & 3f = 17`，ELDO1 的设定完全相同。这个对照也能反过来检查驱动掩码是否真的只覆盖低六位。

ELDO1 用整数除法，`(1080 - 500) / 25` 得到 23，反算 `500 + 23 × 25 = 1075`。单独替换请求时，1074 对应 1050，1075、1080、1099 都对应 1075，1100 对应 1100。900 本身也有精确档位 `0x10`。因此 **驱动的量化只解释了 5 mV，图纸和设定相差的 175 mV 来源于上游两路共用请求。**

PRO3 图纸标题写 AXP318，指南涉及 AXP318W，[PRO3 的 BSP 设备树](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/uboot-board.dts#L375-L400)则以 `axp8191`、地址 `0x36` 描述器件。以上编码根据这份 Boot0 实际使用的驱动给出，无法仅凭命名判定每一版板子的 PMIC 丝印和修订号。

### 换到另一组通道，同一个 560 mV 会怎样？

仅在模拟器中把 TPR3 改为 `0x103800`。此时 bit 20 置位，第二个字节仍是 `0x38`。三次调用实际记录为 DCDC8 请求 1080、ELDO2 请求 1080、ELDO1 请求 560。电压寄存器依次是 `0x19、0x3b、0x3a`，写入的选择码为 `0x3a、0x17、0x02`。最后一路换到了每档 25 mV 的 ELDO1，实际编码对应 `500 + 2 × 25 = 550 mV`。这也解释了为什么一旦换了通道组合，就得重新沿该板网表判断每个请求的去向。该组仅用于验证分支，PRO3 和 A7A 图纸对应前一组。

## 哪些改动真正改变了输出？

把 [A7A 第 2 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192)和[第 7 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L262)分别代入 R6 的 V0.601，原值都是 `0x3800`。两组都对比了 `0x3800` 和 `0x3200`。下表还列出以 PRO3 为基准的 TPR0 翻位与零值回退对照，电压单位均为 mV。

| TPR0 | TPR3 | DCDC7 / ELDO1 请求 | DCDC6 请求 | 解释 |
| --- | --- | --- | ---: | --- |
| `0x4040` | `0x3800` | 1080 / 1080 | 560 | 原始配置 |
| `0` | `0x3800` | 1080 / 1080 | 560 | 只去掉了 bit 6 和 14，bit 16 仍为零 |
| `0x14040` | `0x3800` | 1200 / 1200 | 560 | 仅翻转 bit 16 的离线对照 |
| `0x4040` | `0x3200` | 1080 / 1080 | 500 | `0x32` 即十进制 50，DCDC6 选择码 `0x00`，通道仍使能 |
| `0x4040` | `0` | 1080 / 1080 | 500 | 第三路使用默认值 |

### 把 A7A 的 3800 和 3200 各代一次

假定这次命中第 2 组，实际传到库里的也是这一组。`0x3800 >> 8` 是 `0x38`，乘 10 得 560。换成 `0x3200` 后是十进制 50，乘 10 得 500。两次 bit 20 都是 0，仍然选择 DCDC7、ELDO1、DCDC6，TPR0 也完全没动。到驱动这一步，DCDC6 的选择码从 `(560 - 500) / 10 = 6` 变成 `(500 - 500) / 10 = 0`。两次寄存器 `0x10` 的 bit 5 都保持使能。沿图纸从 DCDC6 走到 RP15，一边连到 SoC 的 DRAML，另一边连到颗粒 VDDQ。再沿 ELDO1 找 RP198，整条路径没有碰到 DCDC6。因此这个改动能把第三路请求降低 60 mV，VDD2L 那 175 mV 的差别还原封不动。

`0x3200` 来自 [Rayson 候选表](../../work/RS1G32LO5D2FDB-31BT.fex)，目的是让 VDDQ 请求对应[该料手册](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf#page=4)中的 0.5 V 工作点。它也会一起影响 SoC 端 DRAML，对 ELDO1 无效。两组的四轮训练消息在这次替换前后逐字节相同，实物电平变动仍会影响信号裕量。TPR3 的 `[19:16]` 另选数据映射，bit 20 另选整组通道，所以这个字不能整体理解成电压。

<a id="evidence"></a>

## 为什么有人会观察到 TPR0 完全没用？

对同一份 PRO3 主组，分别在两份模板中从 `init_DRAM` 跑到返回，监视 TPR0 的四个字节，每次只翻转一位。普通版读取一次，仅 bit 16 改变请求。专用版一次都未读，32 种翻转均不改变前两路。这是两份实现造成的差异。

| 实际执行的代码 | DCDC7 请求 → 设定 | ELDO1 请求 → 设定 | DCDC6 请求 → 设定 |
| --- | ---: | ---: | ---: |
| PRO3 主组，[普通 SD V0.601](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin) | 1080 → 1080 | 1080 → 1075 | 560 → 560 |
| PRO3 主组，[专用 LPDDR5-V0.12](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1_lpddr5.bin) | 1050 → 1050 | 900 → 900 | 560 → 560 |
| A7A 第 2 组，[R6](https://github.com/radxa-build/radxa-a733/releases/tag/rsdk-r6) 的 V0.601 | 1080 → 1080 | 1080 → 1075 | 560 → 560 |
| A7A 第 2 组，[R9](https://github.com/radxa-build/radxa-a733/releases/tag/rsdk-r9) 的 V0.6036 | 1120 → 1120 | 1120 → 1100 | 560 → 560 |

R6 样本取自解压镜像 `0x20000` 的启动块，和普通模板相比仅头部 399 个字节不同。[A7A 的 R6 公开串口记录](https://github.com/radxa-build/radxa-a733/issues/23)也能看到第 2 组、类型 9 和 V0.601。参数文件中另有供 A7Z 使用的组，不能据此断定 A7A 装的是另一种协议的颗粒。R9 样本换成 SPL 内嵌 `ddr.bin`，新版本还读取 `TPR0[27:20]`，`0x07004040` 中的 `0x70` 产生 1120 mV。这个公式不能套回 V0.601。

## VDD2L 是否配错了，为什么还可能开机？

这是一处值得怀疑的配置差异。两份固件用同一组输入就能给出两种设定，说明 PMIC 本身有能力分别给出 1050 和 900。PRO3 和 A7A 第 2 组在训练前的消息都是 `MR13=0x00`、`MR19=0x10`。按 JESD209-5C 表 89、表 103 及 7.7.1.1.1 节的模式定义，MR13[7] 指向双路供电，MR19 低位指向高速核心工作点及 0.5 V I/O 档。单把 MR13 输入改成 `0x80`，消息会变，调压请求仍不变。

若工作期间主要使用 VDD2H，早期训练和短测可能没有覆盖 VDD2L 参与的全部状态。这是能解释部分现象的一种可能性。还没有证据证明颗粒会主动把 1075 mV 降成 900 mV，也无法从代码判断原厂是否误写。以 [Rayson Rev.1.1](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) 的双电压条件举例，独立 VDD2L 为 870 至 970 mV。若这种条件适用且引脚实测 1075 mV，就已经超过该上限 105 mV。实装 A7A 的判断取决于实际料号和模式。

[社区的 Linux 电源记录](https://forum.radxa.com/t/cubie-a7a-v1-10-which-lpddr5-part-is-used-and-why-is-eldo1-vdd2l-at-1-075-v/31924)与驱动设定可以相互印证。要判定实际工作点，还缺同一次启动中 RP198 颗粒侧、VDD2H 和 VDDQ 的波形，以及训练、切频和系统接管期间发出的 MR13、MR19 写命令。MR13 只写，普通 MRR 无法补出这段历史。

[目录](README.md) · [反汇编与回放环境](01-context.md) · [32 项参数](04-fex.md)
