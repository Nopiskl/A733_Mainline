[目录](../zh-CN/README.md) · [Boot0 选组](../zh-CN/02-boot0.md) · [PMU 兼容性](13-pmu-compat.md) · [English](en/pmu-and-bootparam.md#cache)

# 14 A733 训练结果如何经 BSP U-Boot 写回，再交给下次启动的 libdram？

**A7A 的普通 SD 启动里，V0.601 负责从 PHY 和 DRAM 读出部分结果并写进内存，Boot0 把整块 Bootparam 交给后续 BSP U-Boot。U-Boot 按更新请求把它写入启动介质。下次上电，Boot0 校验通过就把这份参数交给 `init_DRAM()`。** 板级 `sys_config.fex` 保持原样。

**缓存命中后，模型中的串口日志仍打印四轮训练成功。** A7A 第 0 组和第 2 组的两次回放中，四轮的 `SequenceCtrl` 都是 `0x125f`，P0 的消息内容和 PHY 初值却发生了变化。单看训练次数和成功码无法判断是否读了缓存。

范围是 Radxa AW2501 的普通 `boot0_sdcard_sun60iw2p1.bin`、`sun60iw2p1` 的 `libdram V0.601` 和 [Radxa U-Boot 的 A7A 配置](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/configs/radxa-cubie-a7a_defconfig#L109-L113)。该配置显式开启 `CONFIG_SUNXI_BOOT_PARAM` 和 `CONFIG_SUNXI_TURNNING_DRAM`。以下从正常启动的 SD 路径讲起。末尾单独说明社区 U-Boot。

## 1. 用两次启动看整条路径

```text
第一次启动，介质上没有可用 Bootparam
  Boot0 选出板级参数，清空 2 KiB 缓冲区
    → 复制 32 个参数，置 transfer_flag bit 0
    → init_DRAM(0, ddr_info)
        → P1、P2、P3、P0 依次启动 PMU
        → 保存 72 个 PHY 码和 8 个 MR 读数，更新参数状态
        → 计算容量，执行简单读写测试
    → Boot0 重新计算校验和，交给 BSP U-Boot
    → U-Boot 校验并保留到 gd->boot_param
    → 正常启动的 board_late_init 设置 TPR1[31]，清更新请求
    → MMC 回调重新计算校验和，写入 4 个扇区

第二次启动，假设上次写入成功且校验通过
  Boot0 仍执行板级选组，但 init_DRAM 收到的是已存的 ddr_info
    → PHY 使用上次的 72 个码，P0 消息按条件使用保存的 MR 值
    → 仍依次启动 P1、P2、P3、P0，本次跳过保存函数
    → U-Boot 收到 transfer_flag=0，跳过本次介质更新
```

这里有三类容易混淆的“写回”。

| 数据 | 谁写、谁读 | 生效时间 |
| --- | --- | --- |
| PMU 发回的时序差值 | [第 13 章第 4 节](13-pmu-compat.md#feedback)所述的 DMEM 反馈，ARM 端用它修正 DDRC 时序 | 本次初始化 |
| 回填后的基本参数和训练扩展区 | `libdram` 写 `ddr_info`，Boot0 传递，U-Boot 有条件保存 | 当前启动，校验通过后也可供后续启动使用 |
| DFS 切频命令 | ARM 初始化时构造频率切换所需的命令 | 运行期切频准备。本次两组样本各自的前后两次启动，75 条命令逐项相同 |

只观察到一份 80 字节的 LPDDR5 训练扩展数据。没有看到为四个 Pstate 各存一份 80 字节，也没有看到把全部 PMU DMEM 和 PHY 寄存器保存到这个区域。

## 2. libdram 到底保存了什么？

[第 0 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L122)和[第 2 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192)在本次测试中均在四轮 PMU 完成、DFI 和 DFS 配置之后，调用一次 [save_phy_2d_training_result](../../analysis/lp5_calls.csv#L357)。从 `init_DRAM` 的反汇编可以还原出下列逻辑。

```c
// 仅摘出核心初始化成功后的相关分支
if (!(p->dram_tpr1 & BIT(31)) && (p->dram_tpr10 & BIT(29))) {
    save_phy_2d_training_result(p);
    if (!(p->dram_tpr10 & BIT(30)))
        p->dram_tpr10 &= ~BIT(29);
}
// 继续处理容量和读写自检，失败时不能按成功路径启动 U-Boot
```

`p` 指向 [Bootparam 中的 ddr_info](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/boot_param.h#L29)。为了方便实板抓取，下表同时列出两个基址。所有偏移均为十六进制字节偏移。

| 相对 Bootparam | 相对 `p` | u32 下标 | 内容 |
| --- | --- | --- | --- |
| `0x018` | — | — | `header.transfer_flag`，bit 0 请求后续 U-Boot 更新 |
| `0x400–0x47f` | `0x00–0x7f` | 0–31 | 原始 32 项及库的回填值，其中 `p[23]` 是 TPR1，`p[27]` 是 TPR10 |
| `0x480–0x4a3` | `0x80–0xa3` | 32–40 | 第一组 9 × 4 个 PHY 码，寄存器起点 `0x0a92009c` |
| `0x4a4–0x4c7` | `0xa4–0xc7` | 41–49 | 第二组 9 × 4 个 PHY 码，寄存器起点 `0x0a92009e` |
| `0x4c8–0x4cb` | `0xc8–0xcb` | 50 | 四个 MR14 回读字节 |
| `0x4cc–0x4cf` | `0xcc–0xcf` | 51 | 四个 MR15 回读字节 |
| `0x600–0x60f` | — | — | 普通 SD Boot0 用于核对当前 SoC 的四个标识字 |

PHY 部分按 `起点 + lane × 0x200 + DBYTE × 0x2000` 读取半字，取低 7 位，每字节存一个码。每个 32 位词从低到高对应四个 DBYTE。这里不强行给两组码命名为特定 Rank、物理延迟或电压。保存函数本身只能证明它们的地址、位宽和复用顺序。

LPDDR5 保存时先对两通道写 MR16=`0x05`，再分别读取 MR14 和 MR15，每个 MR 按 CH0/R0、CH0/R1、CH1/R0、CH1/R1 排列，最后写 MR16=`0x04`。可核对[实际 ARM 调用参数](../../analysis/lp5_calls.csv#L358)。MR14/15 的回读值另存于扩展区，原表的 `dram_mr14` 仍可供其他频点使用。

## 3. 为什么在 U-Boot 头部只看到 32 个字？

[公开 Boot0 的 update_uboot_info](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L148)有两次传递，完整块受宏控制。在[普通 SD 预编译镜像](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)中也能找到这两次传递。下表的偏移只适用于该版本。

| 普通 SD Boot0 文件偏移 | 传递内容 | 用途 |
| --- | --- | --- |
| `0x17156–0x17164` 调 `0x2da0` | 对 SRAM `0x82ca8` 起的 2048 字节重新计算校验和，复制到 `uboot_base + 0x1ff000` | 包括全部 80 字节训练扩展数据 |
| `0x1716c`、`0x17174–0x17180` | 写容量，另将 `0x830a8` 起的 128 字节复制到 `uboot_base + 0x30` | U-Boot 头部基本参数，仅覆盖前 32 个词 |

A7A 配置的 [CONFIG_SYS_TEXT_BASE](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/configs/radxa-cubie-a7a_defconfig#L4) 为 `0x4a000000`，[SUNXI_BOOTPARAM_OFFSET](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/spare_head.h#L79-L80) 为 2 MiB 减 4 KiB。正常启动时 U-Boot 从 `0x4a1ff000` 取完整块。[reserve_boot_param()](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/common/board_f.c#L487-L510)检查校验和和 `bootpara` 魔数，在重定位前复制到保留内存，记录在 `gd->boot_param`。只检查 `uboot_spare_head.boot_data.dram_para` 会漏掉训练扩展区。

## 4. 谁真正写入存储介质？

正常模式下，[board_late_init()](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board_common.c#L739-L781)调用 [sunxi_bootparam_down()](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111)。简化后的路径如下。

```c
bp = gd->boot_param;
if (magic_ok(bp) && bp->header.transfer_flag != 0) {
    // 当前源码没有启用 ALWAYS_DRAM_TRAINING
    ((u32 *)bp->ddr_info)[23] |= BIT(31);  // dram_tpr1
    bp->header.transfer_flag &= ~BIT(0);
    sunxi_flash_download_boot_param();     // 进当前介质的回调
}
```

源码读取请求用了逻辑与 `&&`，实际判断整个字段非零。清除时只清 bit 0。测试中的正常值为 0 或 1，两种判断在这里一致。**置 TPR1[31] 的是 U-Boot，清 TPR10[29] 的是 V0.601。** 两者有不同的写入时机。

[存储分发函数](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flash.c#L117-L120)转到 [MMC 驱动](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141)。它重算校验和，调用 `block_write` 写 4 个 512 字节扇区。按 [MMC 参数区基准](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/mmc/mmc_def.h#L42)和 [BOOT_PARAM_COMMON 映射](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flashmap.c#L72-L75)，默认起点是 `24504 - 8 = LBA 24496`，即介质字节偏移 `0x00bf6000`。本次直接执行普通 SD Boot0 中的地址选择代码，读出的 LBA 是 `24496、24497、24498、24499`。该结果限定在此 SD 模板的默认布局，其他镜像或介质应另查。

另有 [Sprite 下载 Boot0 时更新头部参数](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sprite_download.c#L388-L407)的代码，涉及 32 个基本词。日常启动的上述缓存路径写的是独立的 Bootparam 区。不能据此认为每次启动都会重刷 Boot0 或修改 FEX。

<a id="reuse"></a>

## 5. 第二次启动到底复用了什么？

[回放脚本](../tools/handoff.py#L331)在保存函数入口，给 72 个 PHY 半字注入低 7 位为 `01…48` 的标记，同时置入高位以验证掩码。对 MR14、MR15 分别模拟返回 `20 21 22 23` 和 `24 25 26 27`。这些是十六进制标记，**没有物理调参含义**。经过全志保存、Boot0 交接、U-Boot 格式化和模拟 MMC 写入，再把这 2048 字节原样交给下一次 Boot0。结果见[完整输出](../evidence/bootparam.txt)。

| 观察点 | A7A 第 0 组 | A7A 第 2 组 |
| --- | --- | --- |
| 启动输入 TPR10 → 保存后 | `325f0000 → 125f0000` | `b25f0000 → 925f0000` |
| U-Boot 写入前的 TPR1 变化 | `0 → 80000000` | `0 → 80000000` |
| 首次和第二次 PMU 启动顺序 | 均为 P1、P2、P3、P0 | 同左 |
| 第二次 P1～P3 消息内 MR14/15 | 仍来自表，均为 `2e` | 仍来自表，均为 `1d` |
| 第二次 P0 消息内 MR14 | `20 21 22 23` | `20 21 22 23` |
| 第二次 P0 消息内 MR15 | `24 25 26 27` | **`20 21 22 23`** |
| 保存函数调用次数 | 1 → 0 | 1 → 0 |
| 介质请求写入扇区数 | 4 → 0 | 4 → 0 |

**第二组确实保留了 MR15 的四个读数。** 只在下一次 `init_DRAM` 入口清除第 2 组 `TPR10[31]`，P0 的 MR15 就从重复 MR14 变为使用自己的四个标记。由此可以区分“已保存”和“本轮采用”。这个结果指向 PMU 启动前的输入，不能据此断言训练后 MR15 的最终值。

四个频点对这 72 个 PHY 地址都有明确写入记录。第一次每个地址仅写一次 `0x35`。第二次每轮先写 `0x35`，再逐个写入对应的已存码。启动 PMU 前逐地址复核，全部 72 个低 7 位均匹配。**同一组码被四轮作为初始值使用。** 这与 MR14/15 仅在 P0 采用缓存的行为有区别。

### 还有一个容易漏掉的控制字节

| 消息字段 | 首次 P1、P2、P3、P0 | 缓存命中后 P1、P2、P3、P0 |
| --- | --- | --- |
| `DMEM + 0x10`，SequenceCtrl | 四轮均为 `0x125f` | 四轮均为 `0x125f` |
| `DMEM + 0xce` | `1、1、1、0` | `1、1、1、1` |

社区 [消息结构](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L240)把这段列为保留区，实际 [ARC 寄存器定义](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/dwc_ddrphy_pmu_regs.h#L90)称它为 `PMU_DMEM_CAL_OVERRIDE`。社区[校准流程](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L3575)在该字节非零时仍调用矩阵扫描，但会绕过其中一组 Rank 窗口检查。[另一个分支](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1269)会跳过部分后续写入。

因此，理解 U-Boot 源码中 TPR1 旁边的“不训练”注释时要谨慎。**全志 ARM 端依然会启动 PMU，交给它的输入发生了变化。** 社区代码能解释一个可能的执行差异，原厂 ARC 内部跳过哪些步骤仍待验证。不能仅凭 `SequenceCtrl` 相同推断训练量相同，也没有实测提速数据。

另外给第 0 组仅置 `TPR10[30]=1`，即输入 `0x725f0000`。首轮仍保存 80 字节，bit 29 被保留。U-Boot 照常置 `TPR1[31]`。第二次既没有再调保存函数，也没有采用那 80 字节作为 PHY 和 MR 初值，P0 的 `+0xce` 仍是 0。这说明三个标志要一起看。详见 [第 10 章的 MR14 条件表](10-parameters.md#mr14)。

<a id="debug"></a>

## 6. 调试新颗粒时最有用的三个判断

1. **参数来自哪里？** 普通 SD Boot0 校验魔数、Boot0 校验值、参数块校验和与芯片标识。任一不符都可以退回本次选出的头部参数并重新请求更新。已验证单独破坏一个训练字节、改变 Boot0 校验标识、改变芯片标识都会触发回退。启动日志里 `select dram paraN` 只能说明选组结果。更换同一块板上的 DRAM 并不必然改变这些校验条件，单改本机 FEX 也不会改变板上的 Boot0。参见[选组和缓存交叉实验](../../analysis/bsp_boot0/parameter_source.csv)。
2. **缓存是否落盘？** [U-Boot 外层函数](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L97-L111)没有上送存储回调的返回值。模拟 `block_write` 返回零时，底层进入错误分支，`sunxi_bootparam_down()` 仍返回 0。首轮 RAM 中看到 `TPR1[31]=1` 或更新请求已清除，都不能证明写入成功。优先对比介质只读快照与下一次 Boot0 刚加载的块。串口 `skip update boot_param` 仅说明这次没有更新请求。
3. **命中后训练失败会自动清缓存吗？** 在有效缓存的首次 G 模拟返回 `0xff` 时，两组 `init_DRAM` 都返回 0。普通 SD Boot0 在文件偏移 `0x170cc–0x170d0` 转到错误分支，与[公开入口](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73)一致。在这条路径中没有看到主动删除缓存后按 FEX 重试。校验失败和训练失败要分开排查。

U-Boot 还有一条供观察的路径。[board_helper.c](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board_helper.c#L75-L111)在目标设备树存在 `/dram` 节点且更新路径生效时，尝试写入 `dram_para00` 至 `dram_para95`。可检查 `dram_para23`、`dram_para27` 和 `dram_para32…51`。这是 U-Boot 工作副本的快照，不能替代介质回读，也不能保证所用 Linux DTB 一定带有这些属性。

## 7. 和社区 U-Boot 的关系及复现方法

这里负责持久化的是全志 BSP 的后续 U-Boot。第 11 章讨论的[社区 SPL](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924)从静态模板构造消息并启动 ARC，在该驱动里没有找到相同的 Bootparam 跨启动保存与恢复链。移植社区 PMU 到全志 ARM 端时，应分别验证首次训练与缓存命中两种输入，尤其要看 P0 的 `+0xce`、72 个 PHY 码和 MR14/15。

在仓库 `DDR/` 下按[复现说明](08-replay.md#handoff)准备工具和输入，再执行以下命令。

```sh
python -B docs/tools/fetch.py handoff
python -B docs/tools/handoff.py
```

[脚本](../tools/handoff.py)使用 [Python 依赖](../../analysis/requirements.txt)、ARM GCC、指定版本的 Radxa 公开源码和已有回放模型。它执行 SD Boot0 的加载、取址和整块传递函数，执行 V0.601 ARM 目标文件，并抽取编译 [Radxa U-Boot](https://github.com/radxa/u-boot/tree/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489) 的保留、格式化、校验和 MMC 回调代码。预先把选定组放入模拟头部，使用模板中的 Boot0 校验标识。各阶段由脚本衔接，MMC、芯片标识、PHY、MR 和 PMU 应答都在内存中模拟。未运行完整 U-Boot、原厂 ARC 固件或真实硬件。未改动 FEX、启动镜像或任何实板介质。
