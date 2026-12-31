[目录](../zh-CN/README.md) · [U-Boot 版本边界](07-uboot.md) · [32 项与训练](10-parameters.md#training) · [问题索引](12-discussion.md) · [English](en/power-and-training.md)

# 11 社区 U-Boot 怎样给 A733 的 LPDDR5 做训练？

**ARM 上的 SPL 准备初值并启动训练，DDR PHY 内部的 ARC EM4 小核负责实际测量和校准。** 这里的 PMU 指 PHY Management Unit。社区把这个小核运行的训练程序也用 C 实现了。只看 ARM 端的寄存器表，会漏掉测量过程。

这里看的是工作区里的两套配套补丁。ARM 端是 `upstream-v3-core-bringup`（`32a54a0203d7`），PHY 端是 `upstream-pmu`（`57c2d3202c9d`）。本地官方 `main` 快照 `af98660d5964` 未包含这套 A733 驱动。两套补丁在本地分开存放，本次没有合并编译或上板。作者在 [PMU v2 投稿](https://lore-kernel.gnuweeb.org/u-boot/20261212222452.2930528-1-alastair%40d-silva.org/) 中报告，两套补丁配合使用时，Orange Pi 4 Pro 双 Rank、6 GiB LPDDR5、3600 MT/s 的 SPI NOR 冷启动测试通过 100 次。这个结果限于作者的测试条件。

## 1. ARM 把哪些东西交给 PHY？

```text
ARM / SPL                                    Synopsys DDR PHY
┌────────────────────┐                  ┌───────────────────────────┐
│ 时钟与控制器        │                  │ ARC EM4 / PMU             │
│ 固件镜像与消息      ├────── APB ─────►│ IMEM 程序  ·  DMEM 数据    │
│ 成功、错误或超时    │◄───── 邮箱 ──────┤ 时钟对齐、延迟、阈值校准    │
└────────────────────┘                  └─────────────┬─────────────┘
                                                      ↕
                                                  LPDDR5 颗粒
```

[构建规则](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/Makefile#L55)把 PMU 源码交给 ARC 工具链编译，生成 `dram_sun60i_a733_pmu_fw.h`，也允许用 `PMU_FW` 指定已有镜像。单独看本地 ARM 分支，若未启用配套 PMU 或构建时生成了缺固件占位头，[入口会报错并返回 0](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L33)。

在完整构建中，[mctl_phy_init()](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924) 做的事可以简化为下面的伪代码。

```text
复制 dram_pmu_msg_block，按运行配置修正速率、Rank 和线序选项
配置 PLL、双通道控制器和 PHY 公共寄存器
把 ARC 训练程序写入 IMEM
写入训练前的 PHY 寄存器表
把消息块写入 DMEM，按板级配置设置 CA 和 DQ 引脚映射
把 PHY 控制权交给 ARC，解除复位，通过邮箱等结果
成功后取回控制权，装载 PIE 序列，完成控制器配置，等两通道进入正常模式
```

**IMEM 存程序，DMEM 存参数和工作数据。** [dram_sun60i_a733_tables.h](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307) 里放了初始配置和消息模板。随后的 PIE 序列供 PHY 后续操作使用，执行本轮训练的 ARC 程序另行装入 IMEM。

## 2. PMU 实际怎样找到合适的值？

入口是 [pmu_train_dispatcher()](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1684)。它从 DMEM 取出 `sequence_ctrl`，再结合通道、Rank 和其他标志选择步骤。以下三个例子可以直接跟到计算和写入位置。

| 项目 | 固件在做什么 | 代码 |
| --- | --- | --- |
| 命令地址线 CA | 采集不同延迟下的通过情况，逐根搜索 CA0～CA6 的连续有效区间。取符合条件的宽窗口中心，按引脚映射把延迟写进 PHY。找不到窗口就报告 `PMU_ERR_LPCA_NO_CA_WINDOW` | [窗口搜索](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2383) · [逐线写入](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2537) |
| 数据时钟 WCK 与命令时钟 CK | 对指定通道和 Rank 试 15 个相位位置，记录各数据组反馈翻转的位置，计算对齐值，锁存到 PHY 并把结果记在 DMEM | [相位扫描和提交](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L2391) |
| 数据线采样与参考电压 | 固件提供自测试、延迟微调和二维眼图分析。眼图算法可以按通过区间的宽度加权，求出延迟和参考电压两个方向的中心。没有有效样本时返回错误 | [自测试与延迟校准条件](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1620) · [二维中心计算](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_eye.c#L1288) |

例如某根 CA 线在一段延迟范围内都能正确传输，选靠近中心的位置，就给早到和晚到都留了余量。**每根线的中心可以不同。** 因此一组固定的起始参数可以产生不同的最终延迟。

读代码时要注意，[消息头](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L88)的位名不一定完整描述调用链。例如 bit 6 对应 `PMU_SEQ_SEARCH_WIN`，在这个版本里能从[调度器](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1775)跟到 `pmu_cal_vref_dac_step_adjust(0x13)`，再到 [case 19 的 WCK/CK 对齐](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2264)。不能仅凭位名认定每次都执行全部二维扫描，也不能用社区的函数名给全志闭源固件逐位定性。

<a id="overlap"></a>

## 3. 和 A7A 的 MR、TPR 有什么关系？

用 [A7A 第 0 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L122)与社区 Orange Pi 4 Pro 的默认配置对照。这里只比较初始输入。

| 项目 | A7A 第 0 组经 V0.601 处理 | 社区 SPL |
| --- | --- | --- |
| 训练步骤 | `TPR10=0x325f0000`，取 `[28:16]` 得 `0x125f` | `PMU_SEQ_FULL_TRAIN=0x125f` |
| 颗粒端接、参考电压 | MR11 为 `0x13`，MR12 为 `0x44`，MR14 和 MR15 初值均为 `0x2e` | 四项相同，直接放在消息模板里 |
| PHY 初值 | `TPR6=0x3514`，取 `[14:8]` 得 `0x35` | 直接将 `0x35` 写入同一组 156 个地址 |
| 频点 | `dram_clk=2400`，该组依次启动 P1、P2、P3、P0 | [默认 1800](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/Kconfig#L777)，对应 3600 MT/s。每次 `mctl_phy_init()` 启动一次 PMU |

**[156 个地址逐一核对](../evidence/tpr6.csv)**，可用[训练脚本](08-replay.md#training)重跑。按[社区写表循环](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L289)展开 [AC 和逐线项](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L204)及 [DBYTE 项](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L259)，得到 `4×2 + 4×4×9 + 1×4 = 156` 个不同地址。在 [PRO3 主组和 A7A 第 0、1、2、3、7 组的 V0.601 ARM 回放](../evidence/training-paths.csv)中，单改 `TPR6 0x3514 → 0x3414`，写值变化的地址集合与这 156 个地址完全相同。

其中第 208、209 行展开的 `2×4×9 = 72` 个地址，恰好就是 [第 10 章第 8 节](10-parameters.md#training)里全志保存函数读取的那一组。这个对照确认了初值如何对应，无法证明两份固件会把这 72 个值调成相同结果。

用第一条数据线举例，`0x0a92009c` 和 `0x0a92009e` 对应表的第 208、209 行。在 PRO3 保存实验中，两个读回值的低七位分别落在 `buf+0x80` 和 `buf+0xa4`。同一条线的两个地址相邻，打包后的两项却相隔 36 字节。对照时要跟踪地址和字节位置，不能直接按读取顺序解释缓冲区。

## 4. 校准结果去了哪里？

PMU 可以直接把校准结果写入 PHY 寄存器。ARM 在[邮箱循环](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L518)中处理消息，`0x07` 表示成功，`0xff` 表示致命错误。成功后 ARM 装载 PIE、应用控制器收尾表并等两个通道就绪。调试构建可以打印部分 PHY 状态。这个 ARM 路径里没有看到类似 V0.601 将 72 个 PHY 值和 8 个 MR 回读值打包到参数扩展区、下轮再复用的流程。

[顶层入口](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269)先按双 Rank 尝试，整次初始化报错才重置并按单 Rank 重试。如果 MR8 表明是 12 Gbit 密度的 die，还会换地址映射再初始化一次。这里的重试和全志按多个工作频点训练是两件事。

[ARM 收尾代码](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L799)也有 `MR16 = 0x05 → MR14/15 操作 → MR16 = 0x04` 的顺序。这里传给 `mctl_write_mr_all` 的 MR14/15 命令类型为 1，编码和同文件的 [mctl_read_mr](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L994) 一致。前者只等命令完成，未取回并打包数据。不能把形参里的 `0x00` 解读成将训练好的 Vref 清零。

进一步对照见 [13 · 社区固件的兼容边界](13-pmu-compat.md)。[14 · 写回和恢复](14-bootparam.md#reuse)解释了连续两次启动时，为什么步骤掩码没变，PMU 收到的 MR 初值和校准控制字节却会变化。
