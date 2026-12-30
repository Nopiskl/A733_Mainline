# 07　A733 训练出了什么，为什么还要经过 U-Boot 才能在下次启动复用？

假设一根数据线的信号已经从颗粒送到 SoC，PHY 需要决定在哪个时刻采样。采得过早，电平可能还没稳定。采得过晚，可能已经接近下一个数据。换到另一根线，即使频率相同，合适的采样位置也可能不同。训练就是在当前板子、颗粒和频率下，通过实际收发找到可用的时序和电平范围，再选取有余量的工作点。

训练完成后，有的结果立即写进 PHY，有的要反馈给控制器，还有一小部分由全志的 `libdram` 读出来，交给 BSP U-Boot 保存。追踪这三条去向，就能解释为什么第二次启动拿到了训练数据，日志里却仍然出现四次训练。

## 一轮训练是怎么发起的？

以下是 [V0.601 ARM 端的执行顺序](../analysis/lp5_calls.csv)。C 伪代码只展开 LPDDR5 的常规路径，省略其余参数、调试输出和等待细节。这里的 PMU 是 PHY 内部执行训练程序的微控制器，与板上负责供电的 PMIC 分开。

```c
int mctl_phy_init(dram_para_t *p)
{
    static const unsigned order[] = { 1, 2, 3, 0 };
    unsigned first = (p->dram_tpr13 & BIT(2)) ? 0 : 3;

    ddrphy_phyinit_C_initPhyConfig(p);
    dwc_ddrphy_phyinit_D_loadIMEM(p);
    for (unsigned i = first; i < 4; ++i) {
        unsigned ps = order[i];
        ddrphy_phyinit_C_initPhyConfigPsLoop(ps, p);
        dwc_ddrphy_phyinit_E_setDfiClk(ps, p);
        dwc_ddrphy_phyinit_F_loadDMEM(ps, p);
        mctl_phy_set_address_remapping(p);
        mctl_phy_set_data_remapping(p);

        unsigned status = dwc_ddrphy_phyinit_G_execFW(ps);
        if (status != 0x07)
            return 0;
        dwc_ddrphy_phyinit_I_loadPIEImagePsLoop(ps, p);
    }
    ddrphy_phyinit_I_loadPIEImage(p);
    return 1;
}
```

程序装入 IMEM 一次。每个频点重新设置时钟、初值、引脚映射和 DMEM 消息，然后启动 PMU。ARM 看到的 `0x07` 是这一轮成功的状态。给第一轮模拟返回 `0xff`，这次核心初始化就失败了。[成功和失败样本](../analysis/cases.csv)

固件内部怎样寻找窗口，可以用社区代码中能读到的 CA 搜索举例。假设某根 CA 线在延迟码 12 到 24 之间连续通过，取中间的 18，往前、往后都留有余量。如果另一根线的通过区不同，两根线就可以用不同的码。这个例子说明训练的目标。原厂固件如何取舍多个窗口，仍须和[社区算法](08-pmu.md)分开看。

## 哪些结果只在本次启动生效？

PHY 可以直接使用校准过的采样位置。与此同时，读写路径的延迟差还会影响控制器安排下一笔操作的时间。`mctl_com_set_channel_timing_after_phy` 从 DMEM 和 PHY 寄存器读反馈，再写入 DDRC。例如读转写间隔会随反馈变化。[反馈注入记录](../analysis/feedback.csv)

完成 DFI 握手以后，多频样本还会准备 DFS 切频命令。A7A 两组样本各自的前后两次启动都产生了相同的 75 条命令。它们供运行期切频使用。另存到 Bootparam 的那 80 字节有自己独立的来源。

<a id="save"></a>

## libdram 在四轮结束后只保存了一份 80 字节

[init_DRAM](03-init.md) 在核心初始化成功后判断 `TPR1[31]==0 && TPR10[29]==1`，满足时才调用一次 `save_phy_2d_training_result`。`p` 指向 [ddr_info](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/boot_param.h#L29)，从这里开始前 128 字节是 32 个基本参数，接下来才是训练结果。

| 相对 p 的字节偏移 | 相对 Bootparam | 放入的数据 | 下次命中时的用途 |
| --- | --- | --- | --- |
| `00–7f` | `400–47f` | 参数表和回填字段 | 重新构造控制器、PHY 和消息 |
| `80–a3` | `480–4a3` | 第一组 36 个七位 PHY 码 | 覆盖 36 个初值 |
| `a4–c7` | `4a4–4c7` | 第二组 36 个七位 PHY 码 | 覆盖另外 36 个初值 |
| `c8–cb` | `4c8–4cb` | MR14 的 4 个回读字节 | 供 P0 的 MR14 使用，部分配置也供 MR15 使用 |
| `cc–cf` | `4cc–4cf` | MR15 的 4 个回读字节 | P0 是否独立使用它还取决于 TPR10[31] |

把[保存时的 MR 操作](../analysis/lp5_calls.csv#L357-L369)和 [PHY 地址](evidence/tpr6.csv)合起来，等效的存放关系如下。为突出字节排列，省略 PHY 访问权的切换，用 `read_mr` 和 `write_mr` 简写底层的 `lp5_sw_mr_rd/wr`，展开双通道、双 Rank 样本。

```c
void save_phy_2d_training_result(dram_para_t *p)
{
    uint8_t *b = (uint8_t *)p;
    for (unsigned lane = 0; lane < 9; ++lane)
        for (unsigned group = 0; group < 2; ++group)
            for (unsigned db = 0; db < 4; ++db) {
                uintptr_t a = 0x0a92009c + 2 * group
                            + lane * 0x200 + db * 0x2000;
                b[0x80 + 36 * group + 4 * lane + db] = readw(a) & 0x7f;
            }

    for (unsigned ch = 0; ch < 2; ++ch)
        write_mr(ch, 16, 0x05);
    for (unsigned mr = 14; mr <= 15; ++mr)
        for (unsigned ch = 0; ch < 2; ++ch)
            for (unsigned rank = 0; rank < 2; ++rank)
                b[0xc8 + 4 * (mr - 14) + 2 * ch + rank] =
                    read_mr(ch, rank, mr);
    for (unsigned ch = 0; ch < 2; ++ch)
        write_mr(ch, 16, 0x04);
}
```

每个 lane 先读第一组的 4 个 DBYTE，再读第二组的 4 个 DBYTE。打包时两组分别连续存放。第一条线上的 `0x0a92009c` 和 `0x0a92009e` 只隔两个字节，但回读后分别放在 `p+0x80` 和 `p+0xa4`，相隔 36 字节。MR14 的四个值依次对应 CH0/R0、CH0/R1、CH1/R0、CH1/R1，MR15 也是同一顺序。没有看到把四个频点各存一份，也没有证据能把每个七位码直接换算成电压或时间。

## U-Boot 头部只有 32 个字，另外的 80 字节去哪了？

Boot0 传递了两份长度不同的数据。[公开的 update_uboot_info](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L148)有相应的代码，完整块的传递受编译条件控制。普通 SD 的实际镜像中，两次传递都能找到。

| Boot0 文件偏移 | 数据去向 |
| --- | --- |
| `0x17156–0x17164` | 对 `0x82ca8` 起的完整 2048 字节重算校验和，复制到 `uboot_base + 0x1ff000`，包括扩展区 |
| `0x1716c`、`0x17174–0x17180` | 更新容量，另将 `0x830a8` 起的 128 字节复制到 `uboot_base + 0x30`，这里仅有基本参数 |

A7A 的 [U-Boot 基址](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/configs/radxa-cubie-a7a_defconfig#L4)为 `0x4a000000`，加上 [SUNXI_BOOTPARAM_OFFSET](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/spare_head.h#L79-L80) 得到 `0x4a1ff000`。[reserve_boot_param](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/common/board_f.c#L487-L510) 在重定位前检查 `bootpara` 魔数和校验和，保留整个块，用 `gd->boot_param` 指向它。只看镜像头的 `dram_para` 自然找不到扩展区。

## 真正发出写卡请求的是谁？

正常启动时，[board_late_init](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board_common.c#L739-L781)调用 [sunxi_bootparam_down](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111)。其中的格式化逻辑和介质回调合起来可以简写为

```c
int sunxi_bootparam_down(void)
{
    typedef_sunxi_boot_param *bp = gd->boot_param;
    if (sunxi_bootparam_check_magic(bp) < 0)
        return -1;
    if (!(bp->header.transfer_flag && BOOTPARAM_DOWNLOAD_MASK))
        return -1;
#ifndef ALWAYS_DRAM_TRAINING
    ((uint32_t *)bp->ddr_info)[23] |= BIT(31);
#endif
    bp->header.transfer_flag &= ~BOOTPARAM_DOWNLOAD_MASK;
    sunxi_flash_download_boot_param();
    return 0;
}
```

源码检查时使用逻辑与 `&&`，掩码非零时实际检查整个字段是否非零。清除时才按位清 bit 0。**清 TPR10[29] 的是 libdram，置 TPR1[31] 的是后续的 U-Boot。** 两个动作发生在不同阶段。

[介质分发](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flash.c#L117-L120)进入 [MMC 回调](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141)，重新计算校验和并调用 `block_write`。根据[参数区基准](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/mmc/mmc_def.h#L42)和[分区映射](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flashmap.c#L72-L75)，该 SD 布局起点为 `24504 - 8 = 24496`，共四个 512 字节扇区。下一次 Boot0 读出的 LBA 恰好为 24496 到 24499。这条路径更新独立 Bootparam 区，原 FEX 和 Boot0 镜像头都保持原样。

<a id="reuse"></a>

## 第二次启动还在训练吗？

[两次启动实验](tools/handoff.py)给 PHY 回读注入 `01…48`，给 MR14、MR15 分别注入 `20 21 22 23`、`24 25 26 27`。这些十六进制数字只用来追踪来源。实验执行了 Boot0 的加载和传递函数、V0.601 ARM 代码、从 BSP 源码抽取编译的保留与写回函数，介质、芯片标识和训练应答由模型代替。[两次启动记录](evidence/bootparam.txt)

| 观察点 | A7A 第 0 组 | A7A 第 2 组 |
| --- | --- | --- |
| TPR10 首轮输入及保存后 | `325f0000 → 125f0000` | `b25f0000 → 925f0000` |
| U-Boot 写入前 TPR1 | `0 → 80000000` | `0 → 80000000` |
| 两次启动的 PMU 顺序 | 都是 P1、P2、P3、P0 | 都是 P1、P2、P3、P0 |
| 第二次 P1 至 P3 的 MR14/15 | 表中 `2e` | 表中 `1d` |
| 第二次 P0 的 MR14 | `20 21 22 23` | `20 21 22 23` |
| 第二次 P0 的 MR15 | `24 25 26 27` | `20 21 22 23` |
| 调用保存函数、请求写卡 | 1 次变 0 次，4 扇区变 0 扇区 | 同左 |

第 2 组的 MR15 其实也存了四个读数。只在下一次入口清除 `TPR10[31]`，P0 就重新使用 MR15 自己的四个标记。72 个 PHY 码的用法又不同。四轮都先写 `0x35`，再覆盖成同一组历史值，进入 PMU 前逐个核对，72 个低七位全部相符。

两次的 `SequenceCtrl` 都是 `0x125f`。但 DMEM 的 `+0xce` 从首次的 `1、1、1、0` 变为全 1。[社区固件](08-pmu.md)会用这个字节改变部分检查。由此可见，U-Boot 注释里所谓“不训练”不能理解为不再启动 PMU。原厂 ARC 省去了哪些步骤、节省多少时间，单凭 ARM 端记录还无法回答。

几个反例也说明了复用的边界。只置 `TPR10[30]`，上次仍能保存，但下次用的仍是表中初值。校验和、Boot0 标识或芯片标识不符时会退回头部参数。缓存有效而第一轮训练失败时，这次 `init_DRAM` 直接返回 0。模拟写卡失败时，外层函数仍可能返回 0，所以进入写回函数也不保证下次一定能读到新数据。

## 社区 U-Boot 有没有做同样的写回？

[社区 ARM 收尾代码](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L799-L814)也有 MR16 写 `05`、操作 MR14 和 MR15、MR16 写 `04` 的顺序。这里最容易误解的是中间两个参数里的零。

```c
mctl_write_mr_all(0U, 16, 0x05);
mctl_write_mr_all(1U, 14, 0x00);
mctl_write_mr_all(1U, 15, 0x00);
mctl_write_mr_all(0U, 16, 0x04);
```

这段源码摘录来自 Alastair D'Silva 的 A733 驱动（GPL-2.0+），省略了错误检查。[函数实现](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L390-L419)将首参写入命令类型位。中间两条的类型 1 和同文件 [mctl_read_mr](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L994)使用的读命令编码一致。这里只等待命令完成，未取出四个 Rank 位置的读数加以打包。不能从形参 `0x00` 得出训练好的 Vref 被清零。

社区 SPL 在本次启动中使用训练过的 PHY，继续完成控制器设置。所查 [A733 驱动](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269)中没有发现全志这条保存 80 字节、交给后续 U-Boot 写卡、下次再恢复的链路。所查[官方主线快照](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile)也没有这份 A733 专用实现。

[目录](README.md) · [参数条件](05-mr-tpr.md) · [原厂与社区 PMU](08-pmu.md)
