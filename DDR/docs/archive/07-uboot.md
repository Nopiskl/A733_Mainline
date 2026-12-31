[入口](../zh-CN/README.md) · [Rayson](06-rayson.md) · [下一章 复现](08-replay.md)

# 07 主线、社区实现与 Radxa 的另一条启动路径

## 1. 哪一份代码能回答哪类问题

| 代码线 | 框架和入口 | 当前能用来做什么 |
| --- | --- | --- |
| 官方主线 `main` / `origin/next` | [sunxi 的 board.c](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/board/sunxi/board.c#L656) 与 [Makefile](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile) | 本地提交中没有 A733 专用 DRAM 驱动。不要把 `upstream/` 的本地目录名当作已合入证明 |
| 社区 `upstream-v3-core-bringup` | SPL/XPL 在 [board.c](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/board/sunxi/board.c#L696) 调 `sunxi_dram_init`。由 [Makefile](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/Makefile#L29) 选 A733 驱动 | 可读的 ARM 主机实现，以静态表、条件修正、状态轮询、PMU 邮箱为主。参考 [Orange Pi 4 Pro 配置](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/configs/orangepi_4_pro_defconfig) |
| 社区 `upstream-pmu` | [PMU 架构说明](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/doc/board/allwinner/a733-pmu.rst)、[训练调度器](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1684) | 独立的 ARC EM4 C 实现，可研究训练阶段和消息约定。没有证明与全志镜像代码相同 |
| 社区 LP4 实验 | [Cubie A7Z](https://github.com/InfernoEmbedded/u-boot/blob/f41438a553e2a707dcc14b8e1247917171f75871/configs/cubie_a7z_defconfig) 与 [LP4 改动](https://github.com/InfernoEmbedded/u-boot/blob/f41438a553e2a707dcc14b8e1247917171f75871/arch/arm/mach-sunxi/dram_sun60i_a733.c#L332) | 较早分支，按实验实现看待。不能与另两条不同提交直接混作一次已验证构建 |
| AW2501 | 普通预编译 Boot0 → V0.601 → `dram_size` | 当前 Rayson 的实际分析基准，见 [02](../zh-CN/02-boot0.md) |
| Radxa dlan17 | SPL 早期汇编装入 `ddr.bin`，C 入口接收容量 | 用于对比固件嵌入和其他版本行为 |

这些分支尚未在当前工作中合并、构建并验证整套 SPL 固件。固定版本见 [01](../zh-CN/01-context.md)。

[第 11 章](11-training.md)沿着训练调度器查看 CA 和 WCK/CK 实现，并核对 156 个 PHY 初值与 V0.601 的关系。[第 9 章](09-power.md#evidence)另列 Radxa R6 和 R9 的取样依据。

## 2. 社区 LPDDR5 调用顺序

读 [dram_sun60i_a733.c](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269) 前先检查文件开头 `SUN60I_A733_PMU_FW_MISSING`。缺固件时编译出报错并返回 0 的占位入口。完整路径还依赖适配的 PMU 镜像、生成头和对应消息格式。

```text
sunxi_dram_init
  等待板级电源稳定，设 DMC 时钟
  尝试双 Rank 掩码 3，失败后重置并用单 Rank 掩码 1 重试
  mctl_phy_init
    从 dram_pmu_msg_block 复制消息，按频率、Rank、线序选项修正
    mctl_pre_pmu_init → CCU、控制器表、公共 PHY 表
    装 IMEM → PHY pre-DMEM 写表 → 装 DMEM → 板级重排
    mctl_pmu_run_training → mctl_apply_pie_config
    mctl_apply_post_pmu_config → 等两个通道 normal
  MR8 密度码 5 时按 12 Gbit die 的 3/4 映射重新初始化
  按有效通道和 Rank 读取 MR8 并汇总，必要时 get_ram_size 回退
  返回字节数
```

双 Rank 和单 Rank 都失败时完整路径进入 `hang()`。`12 Gbit` 描述 die 密度，别直接读成整包 12 GB。BSP 入口使用 MiB，社区入口使用字节，比较前先统一单位。

[社区 mctl_phy_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924) 检查消息大小 `0x106`、IMEM 半字数上限 `0x8000`、`CONFIG_DRAM_CLK` 为 24 的倍数。消息速率按 `clamp(clk / 24, 1, 256) × 48` 构造。这里没有沿用 AW2501 的 Bootparam 选组接口。

## 3. dram_sun60i_a733_tables.h 里有什么

[表文件](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h) 是主机写入顺序、PHY 训练输入模板和引擎数据的集合。它和 PMU 的 IMEM 训练程序分开保存。评审时要配合驱动的实际写入函数，保留顺序、重复写和必要轮询。

| 行附近 | 表 | 用途 |
| --- | --- | --- |
| 23 | `dram_umctl2_ch_regs` | 控制器初值，地址映射、时序、DFI 等。运行时按通道、Rank 和密度调整 |
| 112、173 | `dram_phy_init_regs / dram_phy_pre_dmem_regs` | PHY 公共配置和装消息前的 CSR 写入 |
| 307 | `dram_pmu_msg_block` | 3600 MT/s、4:1、DQ 宽度、Rank 掩码、SequenceCtrl 和 MR 模板。MR11=`13`、MR14/15=`2e`，与当前 Rayson 有差异 |
| 343、348 | `dram_ac_pin_swizzle / dram_dq_pin_swizzle` | Orange Pi 4 Pro 的两组 CA 和四组 DQ 排列。不能替代目标 PCB 网表 |
| 365～861 | `dram_pie_*`、`dram_acsm_*` | 稀疏 PIE SRAM 项、序列、指针、补丁、ACSM 数据与控制 |
| 877、893 | `dram_post_pmu_*` | 训练后控制器和收尾写入 |

[写表函数](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L275) 先去除地址高位标签。bit 31 扩展四个 DBYTE，bit 30 扩展两个 AC，bit 29 扩展四个 DBYTE 的九条 lane，slice 步长 `0x2000` 字节、lane 步长 `0x200` 字节。PHY APB 以 16 位写入，控制器一般用 32 位。高位标签不属于物理地址。把表按地址排序、去重或全用 32 位写，都会改变执行语义。

## 4. 对照出的三个差异

1. **协议判型。** 社区头部宏 `UMCTL2_MSTR_LPDDR5=BIT(19)` 被容量和类型显示逻辑使用。通用 [MemoryMapXml](../../references/ddr54.md#memorymapxml) 的 bit 3、1 对应 LP5、LP4，bit 19 落在突发长度字段。V0.601 的同 Rank 样本 `0x03081008` 和 `0x03081002` 都置 bit 19。LP4 实验分支还会清这一位。若继续移植，先固定两种协议样本核对 MSTR0、突发长度和 MRR，不能仅据 bit 19 识别协议。
2. **宏名与寄存器。** 社区 `UMCTL2_DERATEINT_OFFSET=0xc9c` 对应物理 `0x0a110c9c`。DWC 表与 V0.601 的 ODT 函数均指向 ODTMAP，单 Rank 为 1、双 Rank 为 `0x303`。通用 DERATEINT 在频点组 `0xb00`。地址相同、名字有差异时先确认位操作。
3. **原始写值。** [community_table.csv](../../analysis/community_table.csv) 将社区控制器表与历史 LP5 组 2 在公共 C 阶段之前的 CH0 首次写值比较。79 个不同地址中 69 相同、10 不同，另有 7 条重复。差异集中在 ADDRMAP、DRAMSET1TMG、RANKTMG、DFITMG，如 `0x0a100580` 社区 `0x032f0217`、历史组 2 `0x03330217`。比较未执行社区动态修正，参考板也不同。它给出核对点，不能单独证明错误。

## 5. dlan17 和三个库版本

[构建参数](https://github.com/radxa-pkg/u-boot-dlan17/blob/b0091d2f63b8bc867a639d72862de253458de5ff/.github/local/Makefile.local#L75) 传入 [ddr.bin](https://github.com/radxa-pkg/u-boot-dlan17/blob/b0091d2f63b8bc867a639d72862de253458de5ff/awbin/a733/ddr.bin)。[sunxi_libdram.S](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/arch/arm/mach-sunxi/sunxi_libdram.S) 嵌入镜像，[boot0.h](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/arch/arm/include/asm/arch-sunxi/boot0.h#L44) 复制、调用并记录结果。[C 文件](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/arch/arm/mach-sunxi/dram_sun60i_a733.c) 只消费已有容量。

| 版本 | 文件与长度 | 证据范围 |
| --- | --- | --- |
| V0.601 | AW2501 `libdram`，222188 字节 | ELF 静态、普通镜像匹配、ARM 回放、Rayson |
| V0.6035 | dlan17 `allwinner-dramlib`，222696 字节 | 另一个 ELF，使用同一 A7A 输入对比 |
| V0.6036 | dlan17 `ddr.bin`，232409 字节 | 打包固件，做过匹配，没有当作 6035 的 ELF 执行 |

[9 个 CH0 地址差异](../../analysis/versions.csv) 包括四个 RFSHSET1TMG1、四个 ADDRMAP 和新增的 RFSHMOD0 写入。V0.6035 写 `RFSHMOD0=0x387`，bit 8 指向每 Bank 刷新，F0 从 `0x00ab00ab` 变为 `0x00ab0056`。[V0.6035 与 ddr.bin 的匹配](../../analysis/radxa6035_match.csv) 有 43 个唯一函数和 12 个完整数组，匹配部分不能替代实际 V0.6036 时序分析。
