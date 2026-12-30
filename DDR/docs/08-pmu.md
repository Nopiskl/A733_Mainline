# 08　社区 PMU 能把原厂的训练请求全部执行一遍吗？

有一组 LPDDR5 实验，V0.601 交给原厂 PMU 的前 262 字节，和社区固件的输入模板**逐字节相同**。但如果问两套固件能否在同一块板上训练出完全一样的值，这个实验还回答不了。它抓到的是启动程序之前的输入，校准动作发生在这之后。

## libdram 究竟交给了 PMU 什么？

ARM 端装入两类东西。第一类写到 IMEM，里面是 PHY 内部 ARC EM4 要执行的机器指令。第二类写到 DMEM，包含工作频率、通道、Rank、MR、训练步骤和程序工作数据。`SequenceCtrl=0x125f` 是一个选择步骤的位掩码。它不会告诉 PMU 应该以多大步长试相位、如何淘汰异常窗口、如何从一组读数里取最终结果。

社区作者在[实现说明](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/doc/board/allwinner/a733-pmu.rst#L16-L37)中给出了自己的 C 固件和硬件接口。它按相同类型的输入自行执行算法。实际要比较的是两套程序能否接受相同输入、操作相同硬件，并给主机返回兼容的结果。

## 先看哪些输入真正相同

[比对实验](tools/handoff.py)用 ARM GCC 编译社区的[消息结构](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L110)和[模板](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307)。选用 3600 MT/s、双 Rank、开启引脚重排，这时 ARM 对模板的速率、Rank 和开关修正不会变动原值。另一侧执行 V0.601，在每次进入 `dwc_ddrphy_phyinit_G_execFW` 时抓取 DMEM。比较最后一轮 P0 的前 `0x106` 字节，结果如下。

| A7A 输入 | PMU 启动顺序 | P0 速率 | 262 字节中有多少不同 |
| --- | --- | ---: | ---: |
| 第 0 组原表 | P1、P2、P3、P0 | 4800 MT/s | 6 |
| 第 2 组原表 | P1、P2、P3、P0 | 3600 MT/s | 23 |
| 第 0 组仅在内存中将时钟改为 1800，TPR13 改为 `0x61` | P0 | 3600 MT/s | **0** |

[九轮的逐字节记录](evidence/pmu-compat.csv)中，第二行即使速率相同，MR11、MR14/15、MR17、CA Vref 和频点标志等仍有差别。最后一行虽然消息完全相同，实际 CA、DQ 的引脚重排仍由 ARM 另写寄存器。消息相等也没有覆盖整个 PHY 初态。

**DMEM 后面还有工作数据。** 全志在 `+0x46a` 预装的 1334 字节与 [dmem_lpddr5 数组](../analysis/aw601_match.csv#L3)相同。九次快照在消息以外各有 636 个非零字节。社区 [ARM 端](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L436)清空后续空间，再由 ARC 的 [pmu_sdata_init](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1663)写入部分初始值。展开其中 4 个单字节、5 字节命令表、21 字节步骤表，30 个字节在两边同一位置全部相符。这说明有些常量从主机挪到了固件端初始化。其余数据是否都能对应，还没有完整证据。

## 固件怎样找到合适的工作点？

从 [pmu_train_dispatcher](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1684) 往下，可以看到实际的搜索过程。下面三个例子都能跟到社区源码中的计算或写入位置。

| 训练项目 | 社区代码实际做了什么 | 结果的含义 |
| --- | --- | --- |
| CA 命令地址 | [逐根搜索 CA0 到 CA6](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2383) 的连续通过区，取符合条件的宽窗口中心，再[按引脚映射写入](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2537) | 各根线可以有各自的延迟码，找不到窗口会报告错误 |
| WCK 和 CK 对齐 | [按通道、Rank 扫描 15 个相位位置](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L2391)，记录不同数据组反馈翻转的位置，再计算并锁存对齐值 | 使数据时钟与命令时钟满足相对时序要求 |
| 数据采样与参考电压 | [按条件运行自测试和延迟校准](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1620)，[二维算法](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_eye.c#L1288)可根据通过区间宽度加权求中心 | 延迟和电压是两个方向的余量，只有有效读数才能计算 |

以 CA 为例，下面把窗口搜索抽象成 C 逻辑，省略实际的采集、阈值和并列窗口处理。它说明了为什么不同 PCB 使用相同的起始值，也可能得到不同的结果。

```c
for (unsigned ca = 0; ca < 7; ++ca) {
    struct window w = widest_acceptable_pass_run(samples[ca]);
    if (!w.valid)
        return PMU_ERR_LPCA_NO_CA_WINDOW;
    unsigned center = w.left + (w.right - w.left) / 2;
    program_ca_delay(pin_map[ca], center);
}
```

某个函数存在，不代表每一轮都执行。以 bit 6 为例，头文件叫 `PMU_SEQ_SEARCH_WIN`，从[实际分支](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1775)能跟到 `pmu_cal_vref_dac_step_adjust(0x13)`，再进入 [case 19](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2264) 的 WCK/CK 对齐。单从名字无法推出这轮执行了完整二维眼图扫描。

## 训练步骤能否一一对应？

V0.601 接受 13 位步骤字段，社区[已定义的各阶段位](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L88-L108)合并为 `0x17df`。普通样本的 `0x125f` 包含 bit 0、1、2、3、4、6、9、12，全部落在社区定义的范围内。两边默认掩码相同。

只在第 2 组的内存副本中改成 `0x127f`、`0x1a5f`、`0x1fff`，全志主机仍会把这些值传入四轮 DMEM 的 `+0x10`。社区调度器没有找到为 bit 5 和 bit 11 单列的阶段。这里能证明的是 ARM 允许传这两位，原厂 ARC 是否赋予它们特殊含义尚不清楚，不能据此宣称社区缺了两项功能。

此外，[校准代码](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L3575)还检查 `PMU_DMEM_CAL_OVERRIDE`，对应消息 `+0xce`。非零时仍会执行矩阵扫描，但会绕过一组 Rank 窗口检查，[另一分支](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1269)还会跳过部分写入。这也是[缓存命中](07-training.md#reuse)时即使掩码相同，训练工作量仍可能变化的原因。原厂 ARC 对这一字节的处理尚未独立确认。

<a id="feedback"></a>

## 两边能否把结果交到相同位置？

社区有一条[按条件逐通道校准](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2099)的路径。从[写入代码](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1473)和[地址定义](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/dwc_ddrphy_pmu_regs.h#L79)可以对到全志 [mctl_com_set_channel_timing_after_phy 的读取](../analysis/lp5_mmio.csv#L810)。下表是相对 DMEM 起点的十六进制字节偏移。

| 社区变量 | CH0 | CH1 | 向全志主机注入 CH0 反馈后变化的项目 |
| --- | --- | --- | --- |
| `diff_coarse` | `26–27` | `41–42` | 跨 Rank 读间隔 |
| `res_diff` | `28–2b` | `43–46` | 读转写间隔 |
| `res_cross` | `2c–2f` | `47–4a` | 写转读间隔 |
| `diff_fine` | `30–31` | `4b–4c` | 跨 Rank 写间隔和 DFI 写数据延迟 |

例如 [CH0 的反馈实验](../analysis/feedback.csv#L3)往 `+0x28` 放入 `0x0404`，全志主机把读转写间隔从 19 加到 23。这样已经能把社区的写入位置与全志的消费位置对应起来。至于同一条线上两套固件各自会测出多少，仍缺少在同一块板、相同频点和相同 PHY 初态下替换 ARC 固件的对照数据。

因此现有证据支持**部分输入和输出接口一致**。完整替换还涉及工作区初值、各阶段的实际判断、多频切换以及缓存命中时的行为。仅运行配套的社区 SPL 和社区 PMU，也不能单独证明它能直接接在 V0.601 主机代码后面。

[目录](README.md) · [社区 ARM 端](06-community.md) · [训练写回](07-training.md) · [供电配置](09-power.md)
