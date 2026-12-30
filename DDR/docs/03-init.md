# 03　进入 init_DRAM 以后，全志做了什么？

Boot0 把一块内存交给 `init_DRAM(0, buf)`。起初这块内存里写着板子用了什么颗粒、怎样接线、准备跑多快。等函数返回，控制器已经知道怎样寻址和安排读写，PHY 已经在各个频点跑过训练，Boot0 也拿到了可以使用的容量。

下面按 [V0.601 的调用点](../analysis/aw601_refs.csv)和[一次双通道 LPDDR5 的执行顺序](../analysis/lp5_calls.csv)还原。C 伪代码省略日志和寄存器轮询，`dram_para_t` 表示以 `buf` 为起点的参数布局。`BIT(n)` 表示 `1u << n`。函数名沿用 ELF 符号，局部变量、类型和简写的参数列表用于表达逻辑。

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

`dram_vol_set` 先请求 [PMIC 电压](09-power.md)。这一层用非零表示成功。随后才判断需不需要探测颗粒的组织。`TPR13[0]` 置位时，库直接采用表里的 Rank、位宽和地址组织继续初始化。清零时，`auto_scan_dram_config` 可以临时改变配置，多次调用核心初始化，用训练结果和地址是否重叠来缩小范围。探测结束还要按确认的配置再正式初始化一次。

因此 **跳过自动扫描仍然会训练**。PRO3 主组的 `TPR13=0x65` 就是一个例子。它直接进入 `mctl_core_init`，随后依次运行四个频点。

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

`mctl_sys_init` 处理 DDR 时钟源、PLL、复位、门控和总线。PLL 锁定后，控制器才有稳定的时钟去执行后面的命令。

**控制器的大部分配置发生在 `mctl_com_init` 里面。** 它对每个通道分别调用以下函数。这里的控制器指 DDRC，负责把主机的内存请求转换成满足 DRAM 时序约束的操作。

| 函数 | 实际解决的问题 |
| --- | --- |
| `mctl_com_set_controller_config` | 让控制器知道协议、总线组织和哪些 Rank 有效 |
| `mctl_com_set_controller_odt` | 读写不同 Rank 时使用什么端接关系。SoC 引脚的驱动强度另由 PHY 设置 |
| `mctl_com_set_controller_address_map` | 把物理地址中的各位分给列、行、Bank、Bank Group 和 Rank |
| `mctl_com_set_channel_timing`、`auto_cal_timing` | 将部分时间限制换成时钟计数，分别填写刷新、读写转换、ZQ 和 DFI 等时序 |

这个时候总线还没有开放给普通读写。控制器先限制自动刷新和部分 DFI 更新，跳过自身的 DRAM 上电序列，让 PHY 按训练流程操作颗粒。多频样本里控制器时序组按 F3、F2、F1、F0 写入，后面的 PHY 执行顺序另由训练循环决定。[控制器访问记录](../analysis/lp5_mmio.csv)

## mctl_phy_init 把每个频点交给 PHY

`ddrphy_phyinit_C_initPhyConfig` 准备 PHY 公共配置。D 阶段把程序装到 PHY 的指令存储器 IMEM。每切换到一个频点，库再设置该频点的寄存器和 DFI 时钟，用 F 阶段把速率、MR、训练步骤等填入数据存储器 DMEM，配置 CA 和 DQ 的引脚映射。G 阶段启动 PHY 内的微控制器，等待它报告结果。

以 PRO3 为例，P1、P2、P3、P0 各自执行一次 G。一次启动中包含通道信息，两个通道不会自动把四轮变成八轮。每轮成功后还要装入相应的 PIE 序列，供 PHY 后续操作使用。[完整的 C 训练循环](07-training.md)

## 训练结束后为什么还要再写一次控制器？

训练前只能按理论时序和预设参数配置控制器。实际的读写路径延迟要等 PHY 返回后才能知道。`mctl_com_set_channel_timing_after_phy` 读取训练反馈，修正不同 Rank 之间的读写间隔等参数。例如，把反馈中的一个半字改为 `0x0404` 后，控制器 `RANKTMG1` 的一个间隔从 19 变为 23。[反馈与写值的对应关系](../analysis/feedback.csv)

`mctl_dfi_init` 完成控制器和 PHY 的接口握手，`mctl_com_set_controller_after_phy` 退出临时状态、恢复自动刷新。多频路径还会调用 `dfs_cfg` 准备运行时切频命令。到这里，核心初始化才成功返回。

## 最后返回的容量从哪里来？

外层先按条件把训练读数保存在参数扩展区。接着，如果 `PARA2[31]` 已置位，就直接取指定容量。否则 `DRAMC_get_dram_size` 按组织和通道计算容量并写回高半字。例如 `0x00001001` 在这组配置下变成 `0x20001001`，高半字 `0x2000` 即 8192 MiB。

最后的读写自检与前面几个函数的返回值约定相反，非零表示失败。8192 MiB 样本传给自检的第一个参数被限制到 4096，成功后函数仍返回 8192。这个简短的自检只能说明测试范围内的读写成立，不能代表整片内存在所有温度和频率下的稳定性。

[目录](README.md) · [LPDDR5 的 32 个参数](04-fex.md)
