# 03　进入 init_DRAM 以后，全志做了什么？

[English](../03-init.md) · [中文目录](README.md)

上篇追到了这一行。

```c
dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
```

假设这次启动已经选中 Cubie A7A 的 [第 2 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192-L225)，而且没有上一轮的有效参数覆盖它。表里写着 `dram_clk=1800`、`dram_type=9`、`dram_para1=0xa10a`、`dram_para2=0x1001`、`dram_tpr13=0x65`。这几个数里没有一个直接写着“8192 MiB”。但 `init_DRAM` 返回时，Boot0 拿到的恰好就是 8192。

中间发生了什么？如果只看 `init_DRAM` 本身，可能会觉得全志也没做多少事。这个函数只有 308 字节，里面大部分代码在做判断、打印和调用其他函数。真正把控制器和 PHY 配起来的代码，藏在它调用的 `mctl_core_init` 里面。而 `mctl_core_init` 自己只有 18 字节。它和上篇公开板级对象里那个也只有 18 字节的 `init_DRAM` 恰好一样长。前者会把 `mctl_channel_init` 的结果带回来，后者却在返回前清零。

下面就沿这一组参数走一遍。例子里的调用顺序取自 [A7A 第 2 组的 ARM 回放](../../analysis/lp5_calls.csv)，寄存器写值见[配套记录](../../analysis/lp5_mmio.csv)。用到其他组或者人为改变输入的地方会单独说明。C 伪代码保留控制流和关键返回值，省略大部分打印、临时变量和等待细节。`dram_para_t` 代表从 `buf` 开始的布局，`BIT(n)` 是 `1u << n`。

## 最外层决定什么时候继续、什么时候失败

```c
unsigned init_DRAM(int mode, void *buf)
{
    dram_para_t *p = buf;
    unsigned mib;

    /* 入口处的两次 SoC 寄存器读改写 */
    setbits_le32(0x03000160, BIT(8));
    clrbits_le32(0x03000168, 0xff);

    /* 这里只展开 dram_type == 9 的 LPDDR5 路径 */
    if (!dram_vol_set(p))
        return 0;

    if (!(p->dram_tpr13 & BIT(0)) && !auto_scan_dram_config(p))
        return 0;
    if (!mctl_core_init(p))
        return 0;

    if (!(p->dram_tpr1 & BIT(31)) && (p->dram_tpr10 & BIT(29))) {
        save_phy_2d_training_result(p);
        if (!(p->dram_tpr10 & BIT(30)))
            p->dram_tpr10 &= ~BIT(29);
    }

    if (p->dram_para2 & BIT(31)) {
        mib = (p->dram_para2 >> 16) & 0x7fff;
    } else {
        mib = DRAMC_get_dram_size(p);
        p->dram_para2 = (p->dram_para2 & 0xffff) | (mib << 16);
    }

    if (dramc_simple_wr_test(mib > 4096 ? 4096 : mib, 4096) != 0)
        return 0;
    return mib;
}
```

### 第一个参数是 0，库怎么知道自己要初始化 LPDDR5？

回到入口的几条指令就能看出来。函数把第二个参数 `r1` 留在 `r4` 中，后面用 `[r4, #4]` 读取类型。所以调用时传的 0 和 FEX 的 `dram_type` 是两回事。偏移 4 对应 `buf` 的第二个字，这个样本里是 9。

刚进入函数时，先对 `0x03000160` 和 `0x03000168` 做两次读改写。随后有一段较长的循环，往 `buf+0x80` 后面填数据。这段很容易被看成“所有内存开始训练前都会重置历史结果”。它前面其实有类型判断，只有类型 8 且 TPR1、TPR10 的相应位满足条件才进入。这里的 LPDDR5 会越过它，直接走到 `dram_vol_set`。

传给 `dram_vol_set` 的第一个参数现在换成了 `p`，所以同一个指针对应外层的 `r1`、内层的 `r0`。这也是[供电篇](09-power.md)在 `r0 + 0x58` 找到 TPR0 的原因。当前配置下它依次请求 DCDC7、ELDO1、DCDC6，数值为 1080、1080、560 mV。底层每次调压成功返回 0，外层把三次结果相加，成功时却返回第三路电压 560。于是 `if (!dram_vol_set(p))` 能正确识别失败。看到这几个函数有的用零表示成功、有的用零表示失败，要回到调用点看分支方向。

### 已经知道容量，还需要自动探测吗？

这里有三个容易混在一起的过程。**扫描解决的是这块板子到底接了怎样的内存。训练解决的是这些线在当前频率下怎样收发。计算容量则是把已经确定的地址组织换算成 MiB。** 三者发生在不同位置。

第 2 组的 `TPR13=0x65` 最低位为 1，直接跳过了 `auto_scan_dram_config`，所以库信任传进来的组织参数。下面的 `mctl_core_init` 仍然会调用。就算已经知道外面是两个通道、几个 Rank、多少行列，也没法只靠这些数字算出这块 PCB 上每根信号线的最佳采样位置。

把最低位清掉变成 `0x64`，流程会完全不同。为了看清它为什么反复进入控制器初始化，我用同一份 LPDDR5 第 2 组做了[扫描对照](../evidence/lp5-scan.csv)。模型在两处地址上模拟别名，还让第一次启动 PMU 时返回 `0xff`。所谓地址别名，就是控制器以为两个地址不同，实际送到颗粒后却访问同一个存储位置。用这种方法可以在没有实物的情况下观察库怎么判断哪些地址位有效。

| 第几次进入 `mctl_core_init` | PARA1 | PARA2 | TPR13 | 这一轮做什么 |
| ---: | --- | --- | --- | --- |
| 1 | `20b7` | `1001` | `61` | 用临时几何尝试双 Rank，只跑 P0。这次人为让它失败 |
| 2 | `20b7` | `0001` | `61` | bit 12 清零，换单 Rank 再试 P0 |
| 3 | `b0eb` | `0001` | `60` | 进入容量扫描，换第一种临时地址组织 |
| 4 | `6118` | `0001` | `60` | 再换一种组织观察地址是否重叠 |
| 5 | `b0e8` | `0001` | `6067` | 使用探测结果恢复多频，正式执行 P1、P2、P3、P0 |

现在就能解释为什么同一次启动里看到了五次 `mctl_core_init` 和八次 `G_execFW`。前面四次各跑一次 P0，最后一次才跑完整的四个频点。最初传进去的 `0xa10a` 也没有一直保留，扫描期间被换成了几组临时值。

[模型里设置的两个别名](../../analysis/trace.py#L211-L221)相对 DRAM 起点分别为 `0x1000` 和 `0x08000000`。在这种人为条件下，单 Rank 分支算出 512 MiB。如果不让第一轮失败，双 Rank 试探通过，就少一次重试，结果为 1024 MiB。再把 TPR13 改成 `0x4064`，还会省掉对 Rank 和位宽的试探，只剩两次几何探测和一次正式初始化。这几个容量用于识别分支，不能拿来当作 A7A 实物容量。

反过来看，若保持原表 `0x65`，同样把第一轮返回改成 `0xff`，库就直接失败了。这次没有任何上层探测函数在等着换一种组织再试。遇到一次训练失败后又继续启动的日志，首先要弄清楚当时是在探测，还是已经在正式初始化。

## mctl_core_init 先让硬件工作，再建立访问通路

```c
int mctl_core_init(dram_para_t *p)
{
    mctl_sys_init(p);
    return mctl_channel_init(p);
}

/* 展开双通道 LPDDR5 的成功路径 */
int mctl_channel_init(dram_para_t *p)
{
    for (unsigned ch = 0; ch < 2; ++ch) {
        mctl_com_set_bus_config(p, ch);
        mctl_com_init(p, ch);
    }

    if (!mctl_phy_init(p))
        return 0;

    for (unsigned ch = 0; ch < 2; ++ch)
        mctl_com_set_channel_timing_after_phy(p, ch);
    mctl_dfi_init(p);
    mctl_com_set_controller_after_phy(p);
    if (p->dram_tpr13 & BIT(2))
        dfs_cfg(p);
    return 1;
}
```

### 为什么初始化时钟的代码还要全志自己写？

DDR 控制器内部知道如何安排一笔读写，但它不知道 A733 的 PLL 在哪里、复位信号接到哪个门控、哪一路总线先放开。这部分最能看出 SoC 厂商自己的工作。

从 `mctl_sys_init` 开始，先能看到针对总线门控、复位和时钟选择的一系列读改写。之后进入 `_ccm_set_pll_ddr_clk`。以第 2 组的 1800 为例，用 24 MHz 参考时钟计算，倍频字段是 `1800 / 24 - 1 = 74`，也就是 `0x4a`。在 [PLL 访问记录](../../analysis/lp5_mmio.csv#L24-L36)中，`0x02002020` 先写成 `0x01004a00`，接着依次写 `0xc1004a00`、`0xe1004a00`，轮询锁定状态。读回 `0xf1004a00` 时，bit 28 已置位，程序才继续。

这个例子里，`0x4a` 是 ARM 按传入频率计算出来的，锁定位却是模拟器在读取时补上的。前者能解释选频，后者只能证明库确实等待这个条件。板上要经过多长时间才能锁定，不能从这份记录的轮询次数推算。

### DDR Controller 的主体究竟在哪儿？

如果想找类似 DDR IP 原厂 CINIT 的部分，最值得展开的是 `mctl_channel_init` 里面的 `mctl_com_init`。从名字看 `com` 很不起眼，却能连续追到控制器的模式、端接、地址映射和时序设置。反而下文中代码体积最大的几个 `phyinit` 函数，处理的是 PHY。

把第一个通道的[函数调用](../../analysis/lp5_calls.csv#L15-L24)和[寄存器访问](../../analysis/lp5_mmio.csv#L76-L115)交叉起来看，先后做了下面这些事。

| 函数 | 在第 2 组看到的具体操作 | 它解决什么问题 |
| --- | --- | --- |
| `mctl_com_set_bus_config` | 在进入该通道 `mctl_com_init` 前单独调用 | 配置通道总线相关状态 |
| `mctl_com_set_controller_config` | CH0 的 `MSTR0` 写入 `0x03081008` | 让控制器按当前协议、总线组织及有效 Rank 工作 |
| `mctl_com_set_controller_odt` | `ODTMAP` 写入 `0x00000303` | 安排读写不同 Rank 时的端接关系 |
| `mctl_com_set_controller_address_map` | 依次写 `ADDRMAP6、5、4、3` 等，最后还会写 `RFMMOD0` | 定义物理地址中的哪些位送给颗粒的行、列、Bank、Bank Group 和 Rank |
| `mctl_com_set_channel_timing` | 调用 `auto_cal_timing` 等函数，分频点写刷新、行操作、读写转换、ZQ 和 DFI 等时序 | 把协议的时间约束变成控制器使用的计数 |

这里的 `ODTMAP` 很容易和 FEX 里的 `dram_dx_odt` 混淆。可以这样理解，控制器需要知道一次访问期间应该怎样安排不同 Rank 的端接，PHY 还需要知道 SoC 引脚应该选哪一个端接档，颗粒自己的端接则通过 MR11 等配置。它们都带 ODT 这个词，但动的是三处不同的硬件。

### 同一个寄存器为什么出现八个地址？

A733 的这组记录有两个通道，每个通道又有四组频点时序寄存器。先把地址拆开，对照 [DDR54 的地址译码](../../references/ddr54.md#dwc-ddrctl-apb-adrdec)就容易得多。下面用字节地址表示本次观察到的分区。

```c
uintptr_t base = 0x0a100000 + ch * 0x400000;
uintptr_t common = base + 0x10000;
uintptr_t addrmap = base + 0x30000;
uintptr_t timing = base + freq * 0x100000;
```

这样算，CH0 的 `MSTR0` 在 `0x0a110000`，CH1 的同名寄存器就在 `0x0a510000`。CH0 的 `ADDRMAP4` 在 `0x0a130010`。换到时序区，以组内偏移 `0x580` 的 `DFITMG0` 为例，CH0/F0 是 `0x0a100580`，CH0/F3 是 `0x0a400580`，CH1/F3 则是 `0x0a800580`。只有先去掉通道和频点偏移，才看得出这些写入是在配置同一类字段。

这里还有一个更容易看懂的例子。把四次写到组内偏移 0 的 `DRAMSET1TMG0` 单独拿出来，按 ARM 的写入顺序排在一起。

| 控制器时序组 | CH0 地址 | 写入的 32 位值 | 低 8 位计数 |
| --- | --- | --- | ---: |
| F3 | `0x0a400000` | `0x20020305` | 5 |
| F2 | `0x0a300000` | `0x20040609` | 9 |
| F1 | `0x0a200000` | `0x20060a0d` | 13 |
| F0 | `0x0a100000` | `0x20090f13` | 19 |

[同源寄存器定义](../../references/ddr54.md#memorymapxml)中该低字节对应 `T_RAS_MIN`，即行激活后至少保持多久才能预充电。以时间表示的同一段等待，在时钟加快后需要更多周期，因此可以看到低字节逐级增加。最高字节却始终为 `0x20`。这就是为什么移植时不能把整张表简单按主频比例放大。不同字段可能分别受最小周期数、时间换算、工作模式或固定限制控制。

从 `F3` 往 `F0` 写，表示这一刻 ARM 正在准备哪一套控制器参数。稍后 PHY 以 `P1、P2、P3、P0` 启动，表示训练固件的执行顺序。看到前后顺序不同，并不冲突。

<a id="timing"></a>

### F0 的 19 是从哪儿来的，能从参数表里直接改吗？

沿着 [F0 这一段调用](../../analysis/lp5_calls.csv#L85-L93)往前找，最后能看到两次相邻的 `auto_cal_timing`。在 `mctl_com_set_channel_timing` 的 `+0x45c`，程序用 `movs r0, #21` 装入第一个时间值。到 `+0x46e`，紧跟着是 `movs r0, #42`。两次调用的第二个参数一样，来自 `r4`，这一组是 `0x1c2`，即十进制 450。

看到立即数 42，还不能直接认定它是 42 ns。得再看被调函数拿它做了什么。`auto_cal_timing` 先把两个参数相乘，再用 1000 去除，检查余数。若除不尽，商再加一。把每微秒 450 个周期的时钟和以纳秒为单位的等待时间代进去，正好是在算至少要等多少个周期。这里用的是控制器计数所需的 450 MHz，等于本组 1800 的四分之一。把 3600 MT/s 直接放到第二个参数的位置就会差八倍。

```c
static unsigned auto_cal_timing(unsigned ns, unsigned mhz)
{
    unsigned product = ns * mhz;
    return product / 1000 + (product % 1000 != 0);
}

/* mctl_com_set_channel_timing，LPDDR5 样本中的两个相邻调用 */
unsigned precharge = auto_cal_timing(21, mhz);
if (precharge < 2)
    precharge = 2;
unsigned ras_min = auto_cal_timing(42, mhz);
if (ras_min < 3)
    ras_min = 3;
unsigned rc = ras_min + precharge;
```

`42 × 450 / 1000 = 18.9`，要向上取整到 19，所以 `DRAMSET1TMG0` 结尾是 `13`。紧挨着的 `DRAMSET1TMG1` 低字节名为 `T_RC`，限制同一个 Bank 连续两次激活之间的最短间隔。中间除了保持行打开的时间，还得给预充电留够时间。在这个频点，21 ns 换算为 10 个周期，加起来正好 29，即 `0x1d`。因此旁边那笔写入是 `0x0004041d`。[两处寄存器的定义位置](../../analysis/bsp_boot0/ddrc_crosswalk.csv#L2-L3)

再看 F3 更有意思。先算 `42 + 21 = 63` ns 再换算，100 MHz 下只要 7 个周期。但代码分别取整得到 5 和 3，相加是 8。[现场记录](../../analysis/lp5_mmio.csv#L115-L116)写的恰好是 8。即使知道时间常数，合并取整也可能让复现出来的值少一个周期。

为了分清这是恰好算得上，还是这两个寄存器真的用了同一次计算，我在[第二次回放](../tools/lp5_timing.py)里只改动模拟 CPU 传给 `auto_cal_timing` 的实参。返回地址扣掉 Thumb 标记和四字节调用长度，确认调用点为 `mctl_com_set_channel_timing+0x470`，再把前四次也就是 CH0 的 42 临时换成 52。CH1 保持不动。FEX、库文件、ARM 指令和时钟全都没改。

| 时序组 | 计数频率 | CH0 的 tRAS 原值 → 对照 | CH0 的 tRC 原值 → 对照 | CH1 的 tRAS / tRC，两次相同 |
| --- | ---: | ---: | ---: | ---: |
| F3 | 100 MHz | 5 → 6 | 8 → 9 | 5 / 8 |
| F2 | 200 MHz | 9 → 11 | 14 → 16 | 9 / 14 |
| F1 | 300 MHz | 13 → 16 | 20 → 23 | 13 / 20 |
| F0 | 450 MHz | 19 → 24 | 29 → 34 | 19 / 29 |

[两次运行的寄存器原值](../evidence/lp5-timing.csv)把这个关系确定下来了。现在再问这段时序是写死的还是动态算的，答案就很具体了。**V0.601 这条路径上 42 来自指令，频率来自配置，两个寄存器的计数来自运行时计算。** 所以即使换一个频率会看到寄存器跟着变，也不能因此认定 FEX 里藏着可以单独修改 42 的字段。52 只是为了跟踪数据去向而构造的对照值。

### 为什么开始初始化时，反而先关掉了一些正常功能？

因为接下来 PHY 要能控制 DRAM 的命令和数据线。这个阶段如果控制器也按平时的节奏执行自己的上电序列、自动刷新或者发起更新，就会和即将执行的操作相互影响。对照 [DWC LPDDR 初始化流程](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences)和这组实际写入，可以把前置工作分清楚。

- `PWRCTL` 的 bit 11 置位，控制器进入软件请求自刷新的准备状态。后面能看到这个位在握手完成后再清掉。
- `INITTMG0` 的高两位为 3，控制器跳过自己的 DRAM 上电初始化序列。接下来 PHY 仍会向颗粒执行初始化和训练。
- `RFSHCTL0` 的 bit 0 置位，暂时限制控制器的自动刷新。`DFIUPD0` 的高两位置位，限制部分 DFI 更新。
- 在放行 PHY 前，还能看到 `SWCTL`、`DFIMISC` 和 `SWSTAT` 配合修改 DFI 相关控制。这些要按顺序提交，不能只保留每个寄存器的最终值。

这里有一个证据上的细节。自动刷新恢复的写入在这份轨迹中能直接找到。对于 `DFIUPD0`，本次 ARM 直接写记录中还没找到与参考 CINIT 完全相同的恢复动作。因此不能照着原厂参考流程，把没见到的那句写寄存器也补进全志的伪代码。

## mctl_phy_init 把每个频点交给 PHY

进入 `mctl_phy_init` 后，函数名风格突然变了。前面主要是 `mctl_com_*`，这里会反复遇到 `ddrphy_phyinit_C_*`、`dwc_ddrphy_phyinit_D_*`、`lpddr5_phyinit_F_*`。这些字母能和 [Synopsys PHYInit 的阶段调度](../../references/ddr54.md#dwc-ddrphy-phyinit-sequence)对应起来。

如果只看函数大小，也很容易发现这一点。[V0.601 的函数表](../../analysis/aw601_match.csv)里，`ddrphy_phyinit_C_initPhyConfigPsLoop` 有 24764 字节，`dwc_ddrphy_phyinit_I_loadPIEImagePsLoop` 有 13936 字节。入口只有 308 字节，光这两个按频点工作的函数就比入口大得多。它们分别负责准备 PHY 寄存器和装载 PIE 序列。

下面顺着这个样本的第一轮 P1 看。为了突出控制权的变化，保留了真实的阶段名，简化了入参。[全频点循环](07-training.md)在训练篇另有展开。

```c
ddrphy_phyinit_C_initPhyConfig(p);
dwc_ddrphy_phyinit_D_loadIMEM(p);

unsigned ps = 1;
ddrphy_phyinit_C_initPhyConfigPsLoop(ps, p);
dwc_ddrphy_phyinit_E_setDfiClk(ps, p);
dwc_ddrphy_phyinit_F_loadDMEM(ps, p);
mctl_phy_set_address_remapping(p);
mctl_phy_set_data_remapping(p);

if (dwc_ddrphy_phyinit_G_execFW(ps) != 0x07)
    return 0;
dwc_ddrphy_phyinit_I_loadPIEImagePsLoop(ps, p);
```

**为什么已经做了一次 C，进循环还要再做一次 C？** 第一次配置的是公共部分，这个样本里记录到了 45 次 16 位写操作。带 `PsLoop` 的版本要按当前频点配置 PHY，仅 P1 就有 1566 次写操作，涉及 1562 个不同的地址。同一地址有时需要按先后次序写多次，所以只留下最终数值会丢掉动作。[分阶段访问统计](../../analysis/lp5_phy.csv#L2-L11)

**D 和 F 都在给 PHY 拷贝数据，它们有什么区别？** D 装的是程序。独立库中 `imem_lpddr5` 数组长 64160 字节，而装载过程在 `0x0a9a0000` 到 `0x0a9afffe` 共写了 32768 个半字，覆盖整个 64 KiB 的 IMEM 窗口。F 装的是这一轮程序要用的数据，DMEM 从 `0x0a9b0000` 开始。进入下一轮，程序可以继续用同一份，速率、MR 和频点相关的输入却必须重新准备。这也解释了为什么只看到一次装程序，后面却有四次训练。

**为什么做完 F 后还有两个 remapping？** 消息里可以告诉固件有没有启用引脚重排，实际哪根线接哪根线仍要写到 PHY。第一轮中地址重排有 14 次半字写入，数据重排有 32 次。对照第 2 组的两个通道和四个字节组，分别对应两组 7 根 CA 和四组 8 根 DQ 的数量。纠正采样相位以前，得先让固件知道自己在测哪根线。

**到了 G，究竟是谁在做训练？** 此时 ARM 把控制权交给 PHY 中的微控制器。按[原厂 G 阶段](../../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw)和[第一次邮箱访问](../../analysis/lp5_mmio.csv#L624-L636)对照，能看到先向 `0x0aaa0000` 写 1，再向 `0x0aaa0132` 依次写 9、1、0，完成复位与暂停、解除复位、放行。随后轮询 `0x0aaa0008`，从 `0x0aaa0064` 和 `0x0aaa0068` 读取消息，用 `0x0aaa0062` 应答。这次成功回放给了 `0x07`，最后 ARM 又向 `0x0aaa0132` 写 1，停住微控制器。

这个顺序比单纯函数名相似更有说服力。可以认出 ARM 端保留了 PHYInit 的阶段划分、装载方式和启动握手。与此同时，ARM 在这个位置看到的只是邮箱应答。固件究竟试了多少个采样点，要到 ARC 程序内部才能知道。

P1 成功后装入本频点的 PIE 序列，接着 P2、P3、P0 重复循环里的部分，最后再装公共 PIE。**PIE 和刚才的 IMEM 训练程序是两份不同用途的数据。** 用一次训练的最终寄存器快照替代后面的序列装载，无法重现 PHY 后续要执行的操作。

## PMU 已经返回成功，为什么又回到控制器？

可以拿连续的两笔请求来理解。上一笔还在从某个 Rank 读数据，下一笔准备向另一个 Rank 写数据。中间如果切换得太早，数据线上的方向切换就可能来不及。训练前能按规格和配置给一个基础间隔，等 PHY 测完实际路径以后，控制器还需要把一部分延迟差考虑进去。

在本地对照的 [DWC CINIT LPDDR 参考实现](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences)里，`dwc_ddrctl_cinit_apply_training` 在该版本只打印日志并返回成功。若照着这个函数体去理解 A733，会漏掉一段实际工作。全志在 [`mctl_phy_init` 返回到 `mctl_channel_init` 后的调用记录](../../analysis/lp5_calls.csv#L253-L261)里，对 CH0 和 CH1 各调一次 `mctl_com_set_channel_timing_after_phy`。这条处理在类型 9 下出现，类型 8 的对照样本没有这两次调用。

这里怎么确定读回的那些值真影响了 DDRC？每次只在这个函数读取指定 DMEM 半字时，把原本模拟的零换成 `0x0404`，其余输入全部保持原样。把两次运行中同一个控制器字段最后写入的数值并排放在一起，就得到下面的[九项差分](../../analysis/feedback.csv)。

| 改动的 DMEM 半字 | CH0/F0 中随之改变的字段 | 计数的实际变化 |
| --- | --- | --- |
| `+0x26` | `RANKTMG0.diff_rank_rd_gap` | 11 → 15 |
| `+0x28` | `rd2wr_dr`、`rd2wr`、`rd2wr_s` | 19 → 23、17 → 21、15 → 19 |
| `+0x2c` | `wr2rd_dr`、`wr2rd`、`wr2rd_s` | 34 → 38、18 → 22、13 → 17 |
| `+0x30` | `diff_rank_wr_gap`、`dfi_t_wrdata_delay` | 9 → 13、7 → 11 |

拿最后一行来说，改动只发生在 `0x0a9b0030`，控制器那边却有两处一起变化。`0x0a100d04` 从 `0x0000090b` 变成 `0x00000d0b`，`0x0a100584` 从 `0x00070303` 变成 `0x000b0303`。因此一项训练反馈既可以影响 Rank 间隔，也可以影响 DFI 写数据延迟。这里用相同的两个字节是为了看清变化，不能进一步假定任意输入都只做简单加法。

这也回答了一个经常遇到的问题，既然手上有 DDR IP 的初始化软件，为什么还要研究全志自己写的控制器代码？因为参考软件可以告诉我们这一步应该给训练反馈留出处理位置。到了 A733，还得知道反馈从哪里取、不同通道如何组织、需要修改哪些控制器字段，以及怎样让修改生效。`mctl_com_set_channel_timing_after_phy` 就是一个很具体的例子。单从流程相似，无法确定厂商直接沿用了多少行参考 C 代码。

## 最后一次握手到底在等什么？

先前的 `0x07` 是训练固件向 ARM 报告完成。控制器和 PHY 之间还有一层 DFI 接口，双方需要确认可以开始正常工作。把双通道里 CH0 的几次关键操作抽出来，按[真实的读写顺序](../../analysis/lp5_mmio.csv)简写如下。这里 `write_reg`、`set_bits` 和 `wait_bit` 代表对同一通道寄存器的读写与等待。

```c
write_reg(SWCTL, 0);
write_reg(DFIMISC, 0x00011015);
set_bits(DFIMISC, BIT(5));            /* 0x11015 -> 0x11035 */
write_reg(SWCTL, 1);
wait_bit(SWSTAT, 0, 1);
wait_bit(DFISTAT, 0, 1);

write_reg(SWCTL, 0);
clear_bits(DFIMISC, BIT(5));
clear_bits(PWRCTL, BIT(11));
wait_for_normal_mode();
clear_bits(DFIMISC, BIT(0));
write_reg(SWCTL, 1);
wait_bit(SWSTAT, 0, 1);

/* mctl_com_set_controller_after_phy 中的后续操作 */
write_reg(SWCTL, 0);
write_reg(RFSHCTL0, 0);
set_bits(DFIMISC, BIT(14));
write_reg(SWCTL, 1);
wait_bit(SWSTAT, 0, 1);
```

`SWSTAT` 的确认表示这批受控制的修改已被接受，`DFISTAT` 对应 DFI 初始化状态，`STAT` 则用来确认控制器进入正常工作模式。把三个等待都写成一句“等 DDR ready”，以后遇到卡死就很难知道到底卡在谁那里。上面的 `0x11015` 等是这个样本的观测值，原代码还会保留其他位，不能直接拿这些整字常量去覆盖另一种板型。

之后 `dfs_cfg` 在 `0x0a021800` 开始的区域按 16 字节一槽准备运行期切频命令，还会用到 `0x0a021d00` 的数据区。[命令记录](../../analysis/dfs.csv)中的第 0 项就涉及 `PWRCTL`，后面还包括状态检查和其他时序控制。第 2 组得到 75 条，单频实验得到 0 条。这里已经发生的是写入一套以后可以执行的命令，开机过程中并没有因此真的切换 75 次频率。

## 回到最初的问题，8192 MiB 是怎样算出来的？

外层先按条件执行 `save_phy_2d_training_result`，把 72 个 PHY 码和 8 个 MR 回读字节写到参数区后面。[这一段数据后续怎么传给 U-Boot](07-training.md#save)，和计算容量是两件事。现在回过头来展开 `DRAMC_get_dram_size`。

以当前回放涉及的正常编码为限，下面保留了反汇编里的取位方式。`PARA2[31]` 置位的情况已经在上层提前处理。这里的 `rank_code` 是库拿来参与指数运算的编码，只有 0、1 两种值在这些样本中分别对应单、双 Rank。

```c
unsigned DRAMC_get_dram_size(const dram_para_t *p)
{
    unsigned a = p->dram_para1;
    unsigned b = p->dram_para2;
    unsigned t = p->dram_tpr13;
    unsigned col = a & 15;
    unsigned row = (a >> 4) & 255;
    unsigned ba  = (a >> 12) & 3;
    unsigned bg  = (a >> 14) & 3;
    unsigned rank_code = (b >> 12) & 15;

    unsigned shift = col + row + ba + bg + rank_code;
    shift -= ((b & 15) == 0 || (t & BIT(6))) ? 18 : 19;
    unsigned mib = 1u << shift;
    if (t & 0x70000)
        mib = mib * 3 / 4;
    return mib;
}
```

把 `0xa10a` 拆开，列 10 位、行 16 位、BA 2 位、BG 2 位，加起来正好是 30 位。`0x1001` 给出的 Rank 编码为 1，`0x65` 又让 bit 6 置位。于是指数为 `30 + 1 - 18 = 13`，结果就是 `1 << 13 = 8192` MiB。

如果觉得减 18 不直观，也可以换一种算法。当前配置一侧通道是 16 位，每个地址位置对应 2 字节。两通道合计 4 字节，先乘 4 再把字节换成 MiB，就相当于指数加 2 再减 20。只关闭第二通道时，这个样本就要减 19，容量也随之减半。反汇编中的容量公式还会检查 `PARA2` 的整个低四位，不能用这个两通道的例子去定义所有未见过的编码。

[几个单项对照](../../analysis/cases.csv)可以进一步区分计算出的容量和指定的容量。

| 只改变一个条件 | 返回值 | 原因 |
| --- | ---: | --- |
| 第 2 组原表 | 8192 MiB | 双通道、双 Rank，按几何计算 |
| 清 TPR13 bit 6 | 4096 MiB | 当前布局少了一半有效宽度 |
| 置 TPR13 bit 16 | 6144 MiB | 容量按四分之三计算，映射也要匹配 |
| PARA2 换成 `0x90001001` | 4096 MiB | bit 31 已置位，上层直接取 `0x1000` MiB，跳过几何计算 |

正常计算的第 2 组，返回前会把 `8192 = 0x2000` 放进 PARA2 的高半字。所以输入的 `0x00001001` 变成了 `0x20001001`。这也是为什么一次启动前后读到的表可以不同，即使这期间没有修改任何 FEX 文件。

## 打印 DRAM simple test OK，实际测过多少内存？

最后还有一个容易被容量数字误导的地方。`dramc_simple_wr_test` 收到两个参数，本例恰好都是 4096。第一个是经过上限裁剪的 MiB 数，用于计算两个测试窗口之间的距离。第二个才是每个窗口要写多少个 32 位字。等效的 C 逻辑如下。

```c
int dramc_simple_wr_test(unsigned mib, unsigned words)
{
    uintptr_t base = 0x40000000u;
    volatile uint32_t *lo = (volatile uint32_t *)base;
    volatile uint32_t *hi =
        (volatile uint32_t *)(base + ((mib >> 1) << 20));

    for (unsigned i = 0; i < words; ++i) {
        lo[i] = 0x01234567u + i;
        hi[i] = 0xfedcba98u + i;
    }
    for (unsigned i = 0; i < words; ++i) {
        if (hi[i] != 0xfedcba98u + i)
            return 1;
        if (lo[i] != 0x01234567u + i)
            return 1;
    }
    return 0;
}
```

8192 MiB 在调用前被裁剪到 4096，第二个窗口因此在 `0x40000000 + 2048 MiB = 0xc0000000`。两个窗口各 4096 个字，每个只有 16 KiB，一共 32 KiB。写入两组不同的模式再读回，可以发现这两处的明显读写错误或地址重叠。但如果故障只在更高地址、某个温度或变频瞬间出现，短测可能完全看不到它。

最后做了一个很有意思的对照。[六组 LPDDR5 回放](../tools/lp5_scan.py)中，`fixed_pmu_err` 让第一次训练失败，`test_err` 则让四轮训练都成功，只在最后一次自检读回 `0x40000000` 时人为翻转一位。结果如下。

| 返回给 Boot0 的结果 | 已启动几轮 PMU | 有没有调用保存函数 | 返回时 PARA2 |
| --- | ---: | --- | --- |
| 正常返回 8192 | 4 | 有 | `0x20001001` |
| 训练失败，返回 0 | 1 | 没有 | `0x00001001` |
| 自检失败，返回 0 | 4 | 有 | `0x20001001` |

所以即使在 SRAM 里找到了已经回填的容量和训练结果，也不能认定这次启动成功了。最后一行的数据已经留在内存里，Boot0 却会因为返回值为 0 提前退出，后续负责把数据写进介质的 U-Boot 也就没有机会执行。这正是[训练保存与跨启动复用](07-training.md)需要分开讨论的原因。

[目录](README.md) · [LPDDR5 的 32 个参数](04-fex.md)
