# 06　社区 U-Boot 怎样用几张静态表完成 A733 初始化？

[English](../06-community.md) · [中文目录](README.md)

在全志的实现里，`dram_tpr6=0x3514` 要经过取位、循环和地址计算，最后才变成写给 PHY 的一批 `0x35`。翻开社区的 `dram_sun60i_a733_tables.h`，可以直接看到这批地址和 `0x35`。**静态表把一部分原来要在启动时计算的结果提前存了下来。** 至于每根线实际在哪个位置采样，仍由训练固件在启动时决定。

这里区分三份代码。[官方 U-Boot 快照](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile)固定在 `af98660d5964`，未包含这里的 A733 专用驱动。下面的 ARM 代码取自社区分支 `32a54a0203d7`，ARC 训练代码取自另一个社区提交 `57c2d3202c9d`。源码摘录来自 Alastair D'Silva 的 A733 驱动和表，许可为 GPL-2.0+。[ARM 侧开头的条件包含](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L22-L25)会引用 `pmu/sunxi_pmu_abi.h`。固定的 `32a54a0203d7` 这棵树里没有这份头文件，下面解释消息字段和状态常量时使用 [`57c2d3202c9d` 中的定义](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h)。两份代码可以用来对照接口，不能据此认定只取第一份提交就能独立编出完整的训练固件。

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

四条逐线表项覆盖 144 个地址。加上 4 条 AC 表项各写 2 处，以及[一条 DBYTE 表项](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L259)写 4 处，共 156 个地址。在 PRO3 和 A7A 的五个 LPDDR5 组中，把 V0.601 的 TPR6 从 `0x3514` 改成 `0x3414`，变化的地址与上述 [156 个地址](../evidence/tpr6.csv)逐个相同。前两条展开的 72 个地址，恰好还是全志保存函数读取的那一组。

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

## 同一个头文件怎样同时支持单 Rank 和双 Rank？

先在 [dram_umctl2_ch_regs](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L23-L34) 里找两行。对照[全志写控制器的过程](03-init.md)，第一行的地址正是 CH0 的主配置寄存器。

```c
{ 0x0a110000, 0x03081008 },
{ 0x0a110c9c, 0x00000303 },
```

如果把这两对数直接原样写两次，两个问题都解决不了。第一次不一定猜对了 Rank 数，第二个通道的寄存器地址也不在这里。[mctl_pre_pmu_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L892-L908) 把同一张表交给 [mctl_write_regs_offset](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L334-L376) 两次，分别传入通道偏移 0 和 `0x00400000`。其中处理这两行的逻辑可以展开成下面的 C。这里按普通控制器地址简写，省去其他表项和错误返回。

```c
uint32_t addr = regs[i].addr;
uint32_t val  = regs[i].val;
if (addr == 0x0a110000)
    val = (val & ~(0x0fu << 24)) | ((uint32_t)rank_mask << 24);
else if (addr == 0x0a110c9c)
    val = ((uint32_t)rank_mask << 8) | rank_mask;

if (addr >= 0x0a100000 && addr < 0x0a500000)
    addr += ch_offset;
writel(val, addr);
mctl_sync_hardware_state(addr, val);
```

| 这次尝试 | 写 CH0 的 `0x0a110000` | 写 CH1 的 `0x0a510000` | 两侧 `+0xc9c` |
| --- | --- | --- | --- |
| 双 Rank，掩码 3 | `03081008` | `03081008` | `00000303` |
| 单 Rank，掩码 1 | `01081008` | `01081008` | `00000101` |

注意这里先对比 CH0 的地址做修改，最后才搬到 CH1 的地址，所以一处判断就能处理两个通道。PHY 的 APB 地址落在这段通道范围之外，真正的通用写表函数在那里用 `writew` 写半字。看到表结构中 `val` 定义成 `u32`，也不能因此把所有项目都用 32 位写出去。

另一个很有用的例子是 `0x0a130004`。社区把这个地址命名为 `UMCTL2_CH0_ADDRMAP0_REG`，对照 [DDR54 的地址译码](../../analysis/bsp_boot0/ddrc_crosswalk.csv#L75)却是 `ADDRMAP1`。在比较两套实现时，先把地址对齐就不会被名字差一位带偏。社区单 Rank 在这里写 `0x3f3f`，双 Rank 且每颗 die 为 12 Gbit 时写 `0x3f16`，其余情况使用表内原值。这个 `0x3f16` 也能在[全志的容量组织对照](05-mr-tpr.md#freq)里找到。

最后，写完一项并不总能紧接着写下一项。[mctl_sync_hardware_state](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L196-L239) 会识别少数有先后要求的写入。比如 `SWCTL` 写 1 以后要等 `SWSTAT` 确认，`PWRCTL` 写 0 以后要看控制器是否退出自刷新、进入正常模式，触发 MR 命令要等触发位清掉。静态表可以记住当时要写的值，硬件什么时候准备好还得每次自己等。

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

### 只有 262 字节的消息，为什么跟踪到 32768 次写？

看 [mctl_pmu_load_sram](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L431-L449) 的两个循环就清楚了。IMEM 和 DMEM 共用这个函数，`count` 的单位都是半字。

```c
for (i = 0; i < count; i++)
    writew(data[i], (void __iomem *)(sram_base + i * 2));
for (; i < 0x8000; i++)
    writew(0x0000, (void __iomem *)(sram_base + i * 2));
```

装 DMEM 时，第一个循环写 `0x106 / 2 = 131` 个半字，第二个循环继续写 32637 个零。函数上方的注释解释了写满 SRAM 的目的，包括初始化校验位和清掉尾部残留内容。这也解释了为什么对比全志和社区的消息时要先单独截出 262 字节。全志会预装一段非零的工作数据，社区把一些初值留给 ARC 自己填写。[两边的具体差别](08-pmu.md)

### ARM 是怎么知道 ARC 已经跑完了？

[启动和应答代码](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L493-L568)先把 `APB_MUX` 交给 PMU，对复位控制连续写 `9、1、1、0`，再等状态位第一次变成 1。接下来等的是这个位变成 0，表示有一条消息可以取。这里两次等待的方向恰好相反。

```c
/* 简化邮箱循环，省略各处的倒计时和诊断 */
for (;;) {
    wait_poll_bit(0);
    uint32_t status = read_status_lo() | ((uint32_t)read_status_hi() << 16);
    write_handoff_1(0);
    wait_poll_bit(1);
    write_handoff_1(1);
    if (status == PMU_STATUS_SUCCESS) {
        stall_arc();
        return 0;
    }
    if (status == PMU_STATUS_FATAL_ERROR)
        return -EIO;
    /* 其他消息已经应答，继续等下一条。 */
}
```

即使收到最后一条，ARM 也先完成应答再判断结果。按[配套接口定义](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L81-L82)，ARC 通报成功用 `0x07`，致命错误用 `0xff`。全志的 G 函数把成功状态 `7` 留给上一层判断，社区的 `mctl_pmu_run_training` 收到同一个状态后返回 C 函数的成功值 `0`。把这两个返回值拿来直接比较就会把一次成功看成失败。还有一种失败根本没有收到 `ff`，譬如等不到启动或应答释放，源码会返回 `-ETIMEDOUT`。

## 静态方案怎样识别不同容量？

[板级 SPL 入口](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/board/sunxi/board.c#L696)调用 [sunxi_dram_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269-L1313)。先按 `rank_mask=0x03` 尝试双 Rank，失败就重新设置时钟，用 `0x01` 尝试单 Rank。成功后读取 MR8，若密度字段为 5，说明遇到了需要特殊地址映射的 12 Gbit die。相关字段必须在控制器复位期间配置，因此会再初始化一次，最后探测可用容量。

举个具体的组合。假设板上是单 Rank、12 Gbit die，第一次尝试双 Rank 失败，第二次用单 Rank 参数通过。此时只能说明这组设置已经足以发命令读出 MR8。读到密度码 5 以后，[驱动](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1270-L1313)保留单 Rank 掩码，带着 `is_12gb=true` 再走一次前面的初始化。写表函数这次给 `0x0a13001c` 的值是 `0x1f1f0808`，另外给 `0x0a130030` 写 3。经过这次复位和重新配置，地址译码才按四分之三容量组织工作。这里的 12 Gbit 描述单个 die 的密度，不能直接当整板有 12 GB。

这里重复进入训练的原因是尝试另一种组织。全志多频配置中连续四次进入训练，则是给不同频点各跑一轮。这两种次数不能直接作性能比较。

[目录](README.md) · [训练后的保存与复用](07-training.md) · [两套 PMU 的异同](08-pmu.md)
