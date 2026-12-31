[目录](../zh-CN/README.md) · [社区训练](11-training.md) · [Bootparam 写回](14-bootparam.md) · [English](en/pmu-and-bootparam.md)

# 13 社区 PMU 能完整接替全志 V0.601 的 LPDDR5 训练固件吗？

**还不能认定能直接替换，也不能保证训练结果相同。** 对 A733 的 LPDDR5，已经有实证表明两套实现能使用相同的训练前消息、部分内部常量和对应的反馈位置。最强的一组证据是将 A7A 第 0 组在内存中调整到单频 3600 MT/s 后，V0.601 发出的 262 字节消息与社区模板逐字节一致。这个比较停在 PMU 开始执行之前。

范围沿用 [第 11 章](11-training.md)。社区 ARM 代码为 `32a54a0203d7`，PMU 代码为 `57c2d3202c9d`，全志为 AW2501 的 V0.601。这里讨论社区补丁中的 LPDDR5 实现，结论不外推至 LPDDR4 或其他版本。

## 1. libdram 给了 PMU 什么？

ARM 先设置控制器、PHY 和时钟，向 IMEM 装入整份 ARC 程序，向 DMEM 写入训练参数及初始数据，然后启动 PHY 内的 ARC EM4，等邮箱消息。全志的 `dram_tpr10[28:16]` 会进入 DMEM 的 `SequenceCtrl` 字段，选择训练阶段。PMU 自己决定各阶段怎样执行。社区作者在[实现说明](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/doc/board/allwinner/a733-pmu.rst#L16-L37)里说明了基于硬件接口和训练流程独立编写 C 固件的方式。社区固件运行自己的程序，无需逐条翻译全志 IMEM 指令。

```text
V0.601 的 ARM 端       → 参数 + 原厂 ARC 程序 → 测量、校准 → PHY 寄存器、DMEM 反馈和邮箱
社区 U-Boot 的 ARM 端  → 参数 + 社区 ARC 程序 → 测量、校准 → PHY 寄存器、DMEM 反馈和邮箱
```

验证直接替换需要把第一行中的 ARC 程序换成第二行的，保留 V0.601 的调用和收尾流程。这与运行社区 SPL 和配套固件是两个不同实验。

## 2. 输入能对到什么程度？

[比对脚本](../tools/handoff.py#L249)用 ARM GCC 单独编译了[社区消息结构](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L110)及[模板](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307)，提取目标文件中的 262 字节。社区对照条件为 3600 MT/s、双 Rank、打开引脚重排，此时 [mctl_phy_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924) 对速率、Rank 和重排开关的修正保持模板原值。实际 CA、DQ 引脚映射另行写入 PHY。

全志一侧用 [Unicorn 回放](../../analysis/trace.py#L193)执行 V0.601 的 ARM 代码，进入 `dwc_ddrphy_phyinit_G_execFW` 时截取 DMEM，取每组最后一次 P0 的前 `0x106` 字节比较。

| A7A 参数来源 | V0.601 启动顺序 | P0 速率 | 相对社区模板的不同字节数 |
| --- | --- | ---: | ---: |
| [第 0 组原表](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L122) | P1、P2、P3、P0 | 4800 MT/s | 6 / 262 |
| [第 2 组原表](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192) | P1、P2、P3、P0 | 3600 MT/s | 23 / 262 |
| 第 0 组仅在回放中将 `dram_clk` 从 2400 改到 1800、`dram_tpr13` 从 `0x65` 改到 `0x61` | P0 | 3600 MT/s | **0 / 262** |

[九轮消息比对](../evidence/pmu-compat.csv)记录了每轮的速率、差异字节位置和摘要。第三行与社区模板的 SHA-256 均为 `95835c8ecc84ff66c4c7bbbe4a562bc4222b77bdbb43187fc6e2d30770e8c3d5`。原板 FEX 未修改。第二行即使速率相同，频点标志、MR11、MR14、MR15、MR17 和 CA Vref 等仍有差别。差异计数只描述输入，不能用来判定支持了多少功能。

**消息之后还有数据。** 全志在 DMEM 偏移 `0x46a` 处预装的 1334 字节与 [Boot0 的 dmem_lpddr5 数组](../../analysis/aw601_match.csv#L3)逐字节一致。检查的九次启动快照中，消息块之后各有 636 个非零字节。社区 [ARM 装载函数](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L436)会把消息之后的空间清零，ARC 启动时再执行 [pmu_sdata_init](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1663)。

展开这个函数写入的 4 个单字节初值、5 字节命令表和 21 字节步骤映射表，**30 个字节在九份全志快照的相同位置全部一致**。这说明部分相同数据由不同一侧负责初始化。其余区域在两份固件里的实际用途仍需逐项跟踪。不能把 636 个非零字节当成缺失的指令数。

## 3. 能解释所有训练请求吗？

三组正常样本的 `SequenceCtrl` 都是 `0x125f`，与[社区默认值](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L88)相同。该值没有使用 bit 5 和 bit 11。

为检查这个边界，实验只在 A7A 第 2 组的内存副本里改 `TPR10[28:16]`。分别输入 `0x127f`、`0x1a5f` 和 `0x1fff`，全志 ARM 端四轮都把相应值传到 DMEM 的 `+0x10`。社区头文件定义的阶段位合计为 `0x17df`，在[训练调度器](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1735)中也没有找到针对 bit 5、bit 11 的独立阶段分支。

这里能确定的是 ARM 会传这些位。原厂 ARC 也可能将它们作为保留位处理。要判断有无功能缺失，需要看到原厂固件对这些位的实际处理。这个测试没有证明缺失两项训练。

<a id="feedback"></a>

## 4. 结果会写到全志能读到的位置吗？

社区固件有[条件执行的逐通道校准路径](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2099)。[写入代码](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1473)和[地址定义](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/dwc_ddrphy_pmu_regs.h#L79)能与全志 [mctl_com_set_channel_timing_after_phy 的读取记录](../../analysis/lp5_mmio.csv#L810)对应。下表用相对 DMEM 起点的字节偏移，CH1 比 CH0 多 `0x1b`。

| 社区写入的变量 | CH0 | CH1 | 对全志 CH0 注入反馈后受到影响的时序示例 |
| --- | --- | --- | --- |
| `diff_coarse` | `26–27` | `41–42` | 跨 Rank 读间隔 |
| `res_diff` | `28–2b` | `43–46` | 读转写间隔 |
| `res_cross` | `2c–2f` | `47–4a` | 写转读间隔 |
| `diff_fine` | `30–31` | `4b–4c` | 跨 Rank 写间隔、DFI 写数据延迟 |

例如[已有反馈注入实验](../../analysis/feedback.csv#L3)把 CH0 的 `+0x28` 半字从零改成 `0x0404`，全志 ARM 将 `RANKTMG1.rd2wr_dr` 从 19 改成 23。这说明反馈会影响控制器时序。这里的 4 是人工注入值。两份 ARC 固件在相同测量条件下究竟各算出多少，仍未测得。

## 5. 如何验证能否替换？

先在同一块板上固定供电、频率、Rank、布线映射、PHY 初值和消息，保留全志 ARM 端，分别运行原厂与社区固件，明确处理两者对 DMEM 工作区初值的要求。先测单频，再测原表的多频切换和结果复用。每轮记录邮箱、两通道时序反馈、PHY 延迟、Vref、MR 回读和控制器最终时序。先用多次原厂冷启动建立自然波动范围，再比较替换后的稳定性和温度、电压变化下的读写余量。

**能启动、能稳定替代、逐寄存器结果一致是三个不同的判据。** 此处的固件比较只执行了全志 ARM 代码，回放中的[邮箱成功由模型模拟](../../analysis/trace.py#L246)。未运行两份 ARC 固件，也没有做同板替换。现有证据适合用社区源码帮助解释 V0.601 的接口和训练步骤，不能把社区源码当作原厂每个分支的还原结果。

[复现本章实验](08-replay.md#handoff)后，还要区分首次启动与复用旧训练结果。前面的 262 字节完全相同只针对调整后的首次输入。缓存命中时，A7A 的 P0 消息还会改变 MR14/15 来源和 `+0xce`。见[第 14 章](14-bootparam.md#reuse)。
