# 06　社区 U-Boot 怎样用几张静态表完成 A733 初始化？

在全志的实现里，`dram_tpr6=0x3514` 要经过取位、循环和地址计算，最后才变成写给 PHY 的一批 `0x35`。翻开社区的 `dram_sun60i_a733_tables.h`，可以直接看到这批地址和 `0x35`。**静态表把一部分原来要在启动时计算的结果提前存了下来。** 至于每根线实际在哪个位置采样，仍由训练固件在启动时决定。

这里区分三份代码。[官方 U-Boot 快照](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile)固定在 `af98660d5964`，未包含这里的 A733 专用驱动。下面的 ARM 代码取自社区分支 `32a54a0203d7`，ARC 训练代码取自另一个社区提交 `57c2d3202c9d`。源码摘录来自 Alastair D'Silva 的 A733 驱动和表，许可为 GPL-2.0+。这两份提交分别用于解释主机和训练端。

## 一条表项怎样变成 36 次写寄存器？

[表头文件的第 208 至 211 行](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L204-L211)有四条很相似的记录。

```c
{ PHY_BCAST_9LANE | 0x0a92009c, 0x0035 },
{ PHY_BCAST_9LANE | 0x0a92009e, 0x0035 },
{ PHY_BCAST_9LANE | 0x0a9200a0, 0x0035 },
{ PHY_BCAST_9LANE | 0x0a9200a2, 0x0035 },
```

`PHY_BCAST_9LANE` 是给[写表函数](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L275-L315)看的标志。代码取出基地址，跨 4 个数据字节组，每组再走 9 条 lane。把这个分支展开，第一条表项的效果就是

```c
for (unsigned db = 0; db < 4; ++db)
    for (unsigned lane = 0; lane < 9; ++lane)
        writew(0x35, 0x0a92009c + db * 0x2000 + lane * 0x200);
```

四条逐线表项覆盖 144 个地址。加上 4 条 AC 表项各写 2 处，以及[一条 DBYTE 表项](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L259)写 4 处，共 156 个地址。在 PRO3 和 A7A 的五个 LPDDR5 组中，把 V0.601 的 TPR6 从 `0x3514` 改成 `0x3414`，变化的地址与上述 [156 个地址](evidence/tpr6.csv)逐个相同。前两条展开的 72 个地址，恰好还是全志保存函数读取的那一组。

## 文件里的表各自交给谁？

| 静态数据 | 使用者和时机 |
| --- | --- |
| `dram_umctl2_ch_regs` | ARM 在训练前配置两侧控制器，结合 Rank 和容量组织处理例外 |
| `dram_phy_init_regs`、`dram_phy_pre_dmem_regs` | ARM 设置 PHY 的公共寄存器和训练前初值，PHY APB 区按 16 位写 |
| `dram_pmu_msg_block` | 作为本轮训练的消息模板，复制并修正后送入 DMEM |
| `dram_ac_pin_swizzle`、`dram_dq_pin_swizzle` | 描述板上 CA、DQ 实际连线，ARM 单独写入 PHY |
| `dram_pie_*`、`dram_acsm_*` | 训练后装入 [PIE、ACSM 序列及指针](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L710-L745)，供 PHY 执行后续操作 |
| `dram_post_pmu_ch_regs`、`dram_post_pmu_tail_regs` | ARM 在训练后完成控制器配置，随后等待两通道进入正常状态 |

这里面还缺真正执行训练的程序。它来自 `sun60i_a733_pmu_imem`。[PMU 分支的构建规则](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/Makefile#L55)用 ARC 工具链生成固件头，也可以接入已有的 `PMU_FW`。只有表头文件却没有可用固件时，[驱动入口](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L33)有专门的报错路径。

## 静态的消息为什么还要复制一次？

[原始模板](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307-L332)中有这些成员，下面摘出与时钟、Rank 和端接有关的几行。

```c
.dram_rate_mts   = 3600,
.sequence_ctrl   = PMU_SEQ_FULL_TRAIN,
.ch0_dq_width    = 16,
.ch0_rank_en     = 0x03,
.ch1_dq_width    = 16,
.ch1_rank_en     = 0x03,
.mr11            = { 0x13, 0x13, 0x13, 0x13 },
.mr14            = { 0x2e, 0x2e, 0x2e, 0x2e },
.mr15            = { 0x2e, 0x2e, 0x2e, 0x2e },
.mr17            = { 0x06, 0x2e, 0x06, 0x2e },
```

例如 MR17 的第二、第四个字节已经是 `0x2e`。全志先读 `0x06` 再补位，社区把补位后的四个结果直接放在模板里。但运行时还可能发现只有一个 Rank，所以下面的 [mctl_phy_init 原码](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924-L939)操作的是局部副本。

```c
struct pmu_message_block msg = dram_pmu_msg_block;
int ret;

BUILD_BUG_ON(sizeof(msg) != 0x106);
BUILD_BUG_ON(ARRAY_SIZE(sun60i_a733_pmu_imem) > 0x8000);
BUILD_BUG_ON(CONFIG_DRAM_CLK % 24 != 0);

msg.dram_rate_mts = clamp((u32)CONFIG_DRAM_CLK / 24U, 1U, 256U) * 48U;
msg.ch0_rank_en = rank_mask;
msg.ch1_rank_en = rank_mask;
if (!IS_ENABLED(CONFIG_DRAM_SUN60I_A733_PIN_SWIZZLE))
    msg.dq_swap_en = 0;
```

这里同时说明了静态表的限制。改变 `CONFIG_DRAM_CLK` 确实会影响 PLL 和消息速率，但以上赋值不会重新推导整张时序表、MR 或板级阻抗。默认 1800 MHz 对应 3600 MT/s，不能根据这个公式单独推断另一种速率已经适配完成。

## 从 ARM 交给 ARC 的那一刻发生了什么？

[mctl_phy_init 后半段](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L940-L974)分两次写 PHY SRAM。以下把每次出错立即返回的写法合并，保留了装载和启动的先后关系。

```c
if ((ret = mctl_pre_pmu_init(rank_mask, is_12gb)))
    return ret;
mctl_pmu_load_sram(SUNXI_DRAM_PHY_IMEM_BASE, sun60i_a733_pmu_imem,
                   ARRAY_SIZE(sun60i_a733_pmu_imem));
if ((ret = mctl_write_regs(dram_phy_pre_dmem_regs,
                           ARRAY_SIZE(dram_phy_pre_dmem_regs))))
    return ret;
mctl_pmu_load_sram(SUNXI_DRAM_PHY_DMEM_BASE, (const u16 *)&msg,
                   sizeof(msg) / sizeof(u16));
mctl_phy_load_pin_swizzle();
if ((ret = mctl_pmu_run_training(log_err)))
    return ret;

writew(0, (void __iomem *)(SUNXI_DRAM_PHY_CTRL_BASE + PMU_REG_APB_MUX));
if ((ret = mctl_apply_pie_config()))
    return ret;
if ((ret = mctl_apply_post_pmu_config(rank_mask, is_12gb)))
    return ret;
/* 随后分别等待 CH0、CH1 进入正常模式 */
```

第一份是 ARC 执行的程序，第二份是它要处理的 262 字节参数。[邮箱处理](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L489-L568)交出 APB 控制权、解除 ARC 复位，逐条应答状态消息，直到收到成功、致命错误或等待超时。只有成功以后 ARM 才继续装载 PIE。

## 静态方案怎样识别不同容量？

[板级 SPL 入口](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/board/sunxi/board.c#L696)调用 [sunxi_dram_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269-L1313)。先按 `rank_mask=0x03` 尝试双 Rank，失败就重新设置时钟，用 `0x01` 尝试单 Rank。成功后读取 MR8，若密度字段为 5，说明遇到了需要特殊地址映射的 12 Gbit die。相关字段必须在控制器复位期间配置，因此会再初始化一次，最后探测可用容量。

这里重复进入训练的原因是尝试另一种组织。全志多频配置中连续四次进入训练，则是给不同频点各跑一轮。这两种次数不能直接作性能比较。

[目录](README.md) · [训练后的保存与复用](07-training.md) · [两套 PMU 的异同](08-pmu.md)
