# 08　社区 PMU 能把原厂的训练请求全部执行一遍吗？

[English](../08-pmu.md) · [中文目录](README.md)

有一组 LPDDR5 实验，V0.601 交给原厂 PMU 的前 262 字节，和社区固件的输入模板**逐字节相同**。但如果问两套固件能否在同一块板上训练出完全一样的值，这个实验还回答不了。它抓到的是启动程序之前的输入，校准动作发生在这之后。

## libdram 究竟交给了 PMU 什么？

ARM 端装入两类东西。第一类写到 IMEM，里面是 PHY 内部 ARC EM4 要执行的机器指令。第二类写到 DMEM，包含工作频率、通道、Rank、MR、训练步骤和程序工作数据。`SequenceCtrl=0x125f` 是一个选择步骤的位掩码。它不会告诉 PMU 应该以多大步长试相位、如何淘汰异常窗口、如何从一组读数里取最终结果。

社区作者在[实现说明](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/doc/board/allwinner/a733-pmu.rst#L16-L37)中给出了自己的 C 固件和硬件接口。它按相同类型的输入自行执行算法。实际要比较的是两套程序能否接受相同输入、操作相同硬件，并给主机返回兼容的结果。

## 先看哪些输入真正相同

[比对实验](../tools/handoff.py)用 ARM GCC 编译社区的[消息结构](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L110)和[模板](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307)。选用 3600 MT/s、双 Rank、开启引脚重排，这时 ARM 对模板的速率、Rank 和开关修正不会变动原值。另一侧执行 V0.601，在每次进入 `dwc_ddrphy_phyinit_G_execFW` 时抓取 DMEM。比较最后一轮 P0 的前 `0x106` 字节，结果如下。

| A7A 输入 | PMU 启动顺序 | P0 速率 | 262 字节中有多少不同 |
| --- | --- | ---: | ---: |
| 第 0 组原表 | P1、P2、P3、P0 | 4800 MT/s | 6 |
| 第 2 组原表 | P1、P2、P3、P0 | 3600 MT/s | 23 |
| 第 0 组仅在内存中将时钟改为 1800，TPR13 改为 `0x61` | P0 | 3600 MT/s | **0** |

[九轮的逐字节记录](../evidence/pmu-compat.csv)中，第二行即使速率相同，MR11、MR14/15、MR17、CA Vref 和频点标志等仍有差别。最后一行虽然消息完全相同，实际 CA、DQ 的引脚重排仍由 ARM 另写寄存器。消息相等也没有覆盖整个 PHY 初态。

### 同样是 3600 MT/s，为什么还差 23 个字节？

先只看 A7A 第 2 组的 P0。把 [FEX 原表](../evidence/matrix.csv)和[社区模板](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307-L332)放在一起，很容易觉得只差几项 MR。再按 PMU 看到的顺序展开，差异就变成下面这样。左边的偏移相对 DMEM 起点，以字节计。

| 区域 | 全志 A7A 第 2 组 | 社区模板 | 不同字节数 |
| --- | --- | --- | ---: |
| `06a…06d`，MR11 | `1b 1b 1b 1b` | `13 13 13 13` | 4 |
| `076…079`，MR14 | `1d 1d 1d 1d` | `2e 2e 2e 2e` | 4 |
| `07a…07d`，MR15 | `1d 1d 1d 1d` | `2e 2e 2e 2e` | 4 |
| `082…085`，MR17 | `86 ae 86 ae` | `06 2e 06 2e` | 4 |

三个输入字就解释了 16 个不同的消息字节。MR14 在这次新训练里同时给 MR15 提供初值，所以占八个。MR17 的第二和第四槽要和 `0x28` 做或，两边都做了这个处理，差异仍然保留在 bit 7。余下七处是 `004、01c、0f0、0f2、0f3、103、104`。这时不必猜是不是时钟没改对，表示速率的 `+0x06、+0x07` 这两个字节恰好相等。

换回第 0 组，刚才四行 MR 的差异都消失了，速率两个字节却变了。按小端展开，4800 是 `c0 12`，3600 是 `10 0e`。加上 `004、0f0、0f2、0f3` 就是记录里的六处。最后一组对照把第 0 组时钟改到 1800 MHz，并且关掉多频，才得到零差异。这里改变了两个条件，不能把这个结果说成只改时钟就能匹配。更不能把这份内存里的对照组当成已经通过板上验证的新 FEX。

**DMEM 后面还有工作数据。** 全志在 `+0x46a` 预装的 1334 字节与 [dmem_lpddr5 数组](../../analysis/aw601_match.csv#L3)相同。九次快照在消息以外各有 636 个非零字节。社区 [ARM 端](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L436)清空后续空间，再由 ARC 的 [pmu_sdata_init](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1663)写入部分初始值。展开其中 4 个单字节、5 字节命令表、21 字节步骤表，30 个字节在两边同一位置全部相符。这说明有些常量从主机挪到了固件端初始化。其余数据是否都能对应，还没有完整证据。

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

### 跟着 bit 6 实际走一遍，15 个相位是怎么来的？

`0x125f & 0x40` 非零。[调度器](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1775-L1783)在这个条件下先准备工作区，把当前阶段值写成 `0x0040`，调用 `pmu_cal_vref_dac_step_adjust(0x13U)`，回来以后才写 `0x8040`。这次调用的参数 `0x13` 是十进制 19，所以接着看 [switch 中的 case 19](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2264-L2266)，执行的是 `pmu_cal_wck_ck_align_pulse_send(channel, rank)`。如果读到带 Vref 字样的函数名就停下来，会以为这里一定是在调参考电压。

在[实际的相位扫描循环](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L2391-L2429)里，同一个位置有两个表示法。下面保留原来的取值方式，用辅助函数简写锁存、发脉冲和读反馈。

```c
for (unsigned iter = 0; iter <= 14; ++iter) {
    int tap = iter < 8 ? 7 - (int)iter : (int)iter + 1;
    int pos = iter < 8 ? -tap : (tap & 7);
    latch_phase((tap << 4) | tap);
    send_pulse_and_sample();
    for_each_active_slice(s) {
        unsigned now = feedback_bit0(s);
        if (now != previous[s]) {
            previous[s] = now;
            edges[s][n[s]++] = pos;
        }
    }
}
```

第一次的 `tap` 为 7，写入的两个半字节合起来是 `0x77`，逻辑位置为 −7。第八次到 0。接着硬件码从 9 到 15，逻辑位置从 +1 到 +7。换句话说，这个循环跨过了 15 个相对位置，中间没有重复采两次零。每次除了存样本，还把反馈发生翻转的位置单独记下来，实际代码同时跟踪两位反馈。若从 −2 到 −1 时第一次翻转，记录的是 −1。后面还要根据翻转次数、末尾状态和有效数据组决定如何算最终值。这里的 15 个位置和通过区间来自社区实现，不能据此声称原厂固件也一定使用相同的步数与取舍规则。

## 训练步骤能否一一对应？

V0.601 接受 13 位步骤字段，社区[已定义的各阶段位](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L88-L108)合并为 `0x17df`。普通样本的 `0x125f` 包含 bit 0、1、2、3、4、6、9、12，全部落在社区定义的范围内。两边默认掩码相同。

只在第 2 组的内存副本中改成 `0x127f`、`0x1a5f`、`0x1fff`，全志主机仍会把这些值传入四轮 DMEM 的 `+0x10`。社区调度器没有找到为 bit 5 和 bit 11 单列的阶段。这里能证明的是 ARM 允许传这两位，原厂 ARC 是否赋予它们特殊含义尚不清楚，不能据此宣称社区缺了两项功能。

此外，[校准代码](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L3575)还检查 `PMU_DMEM_CAL_OVERRIDE`，对应消息 `+0xce`。非零时仍会执行矩阵扫描，但会绕过一组 Rank 窗口检查，[另一分支](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1269)还会跳过部分写入。这也是[缓存命中](07-training.md#reuse)时即使掩码相同，训练工作量仍可能变化的原因。原厂 ARC 对这一字节的处理尚未独立确认。

<a id="feedback"></a>

## 两边能否把结果交到相同位置？

社区有一条[按条件逐通道校准](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2099)的路径。从[写入代码](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1473)和[地址定义](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/dwc_ddrphy_pmu_regs.h#L79)可以对到全志 [mctl_com_set_channel_timing_after_phy 的读取](../../analysis/lp5_mmio.csv#L810)。下表是相对 DMEM 起点的十六进制字节偏移。

| 社区变量 | CH0 | CH1 | 向全志主机注入 CH0 反馈后变化的项目 |
| --- | --- | --- | --- |
| `diff_coarse` | `26–27` | `41–42` | 跨 Rank 读间隔 |
| `res_diff` | `28–2b` | `43–46` | 读转写间隔 |
| `res_cross` | `2c–2f` | `47–4a` | 写转读间隔 |
| `diff_fine` | `30–31` | `4b–4c` | 跨 Rank 写间隔和 DFI 写数据延迟 |

例如 [CH0 的反馈实验](../../analysis/feedback.csv#L3)往 `+0x28` 放入 `0x0404`，全志主机把读转写间隔从 19 加到 23。这样已经能把社区的写入位置与全志的消费位置对应起来。至于同一条线上两套固件各自会测出多少，仍缺少在同一块板、相同频点和相同 PHY 初态下替换 ARC 固件的对照数据。

因此现有证据支持**部分输入和输出接口一致**。完整替换还涉及工作区初值、各阶段的实际判断、多频切换以及缓存命中时的行为。仅运行配套的社区 SPL 和社区 PMU，也不能单独证明它能直接接在 V0.601 主机代码后面。

[目录](README.md) · [社区 ARM 端](06-community.md) · [训练写回](07-training.md) · [供电配置](09-power.md)
