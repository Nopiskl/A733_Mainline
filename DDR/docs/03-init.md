[入口](README.md) · [Boot0](02-boot0.md) · [下一章 FEX](04-fex.md)

# 03 从 init_DRAM 到可用内存

先看 [V0.601 主机库](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram) 的 `mctl_channel_init`。前半段分通道设置控制器，中间调 PHY，后半段把训练反馈合回控制器并完成 DFI。最外层 `init_DRAM` 负责供电、扫描、训练保存、容量和自检。需要读控制器实现时，直接从 `mctl_com_init` 和 `mctl_com_set_channel_timing` 开始。

## 1. 便于移植的伪代码

下图把成功路径拆成两层，错误分支和临时状态有简化。原符号可查询 [调用点](../analysis/aw601_refs.csv) 和 [多频执行轨迹](../analysis/lp5_calls.csv)。图中 `prepare_*`、`configure_*` 等概括性名称是说明用伪代码。

```text
init_DRAM(0, p):
    prepare_soc_controls_and_optional_lp4_data(p)
    if dram_vol_set(p) == 0: return 0
    if bit(p.tpr13, 0) == 0:
        if auto_scan_dram_config(p) == 0: return 0
    if mctl_core_init(p) == 0: return 0
    if bit(p.tpr1, 31) == 0 and bit(p.tpr10, 29):
        save_phy_2d_training_result(p)
        if bit(p.tpr10, 30) == 0: clear_bit(p.tpr10, 29)
    if bit(p.para2, 31):
        MiB = (p.para2 >> 16) & 0x7fff
    else:
        MiB = DRAMC_get_dram_size(p)
        p.para2 = (p.para2 & 0xffff) | (MiB << 16)
    if dramc_simple_wr_test(min(MiB, 4096), 4096) != 0: return 0
    return MiB

mctl_core_init(p):
    mctl_sys_init(p)                           // 复位、门控、MBUS、PLL
    mctl_channel_init(p):
        for ch in enabled_channels:
            mctl_com_set_bus_config(...)
            mctl_com_init(...)                // DDRC 前置和时序
        mctl_phy_init(...):                    // 失败向上传播
            C_common()
            D_loadIMEM()
            for state in ([1,2,3,0] if DFS else [0]):
                C_initPhyConfigPsLoop(state)
                E_setDfiClk(state)
                F_loadDMEM(state)
                remap_CA_and_DQ()
                if G_execFW() != 7: fail_current_attempt()
                I_loadPIEImagePsLoop(state)
            I_loadPIEImage()
        if p.type == 9:
            for ch in enabled_channels:
                mctl_com_set_channel_timing_after_phy(...)
        mctl_dfi_init(...)
        mctl_com_set_controller_after_phy(...)
        if DFS: dfs_cfg(...)
```

`auto_scan_dram_config` 可能临时关多频，多次进入核心。历史 [LP4 回退实验](../analysis/core_entries.csv) 模拟双 Rank 训练失败和两处地址别名，看到双 Rank、单 Rank、两次几何探测、一次正式初始化，合计五次核心入口、八次 G。当前 Rayson 跳过扫描，一次核心入口、一次 G。G 的次数按频点和尝试计，双通道不会自动乘二。

## 2. 控制器 DDRC 在哪里

| 实际函数或阶段 | 功能 | 证据与定位 |
| --- | --- | --- |
| `dram_vol_set`、`mctl_sys_init` | 平台 PMIC、PLL、时钟、门控、复位。1800 样本 PLL 编码 `floor(1800/24)-1 = 0x4a`，等 `0x02002020[28]` | [调用顺序](../analysis/lp5_calls.csv) · [主机访问](../analysis/lp5_mmio.csv) |
| `mctl_com_set_controller_config`、`*_odt`、`*_address_map` | MSTR0、ODTMAP、ADDRMAP、RFM 等。控制器 Rank 映射和 SoC PAD 阻抗应分别检查 | [83 个寄存器对应表](../analysis/bsp_boot0/ddrc_crosswalk.csv) |
| `mctl_com_set_channel_timing`、`auto_cal_timing` | 训练前时序、刷新、ZQ、Rank 和 DFI。多频控制器写 F3 → F2 → F1 → F0。部分时间按 `ceil(ns × MHz / 1000)` 换为计数 | SD 文件 `0xf18c`。按字段确认时钟单位 |
| `mctl_com_init` 中的前置动作 | 软自刷新、控制器跳过自己的 DRAM 上电例程、临时限制自动刷新和 DFI 更新，释放 DFI reset | [通用 LPDDR 序列](../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) |
| `mctl_com_set_channel_timing_after_phy` | LP5 消费 DMEM/CSR 结果并重算部分控制器时序 | SD `0x101c0`，980 字节全匹配。见第 4 节 |
| `mctl_dfi_init`、`mctl_com_set_controller_after_phy` | 完成握手、退出软件自刷新、恢复自动刷新 | SD `0x47fc` 为 DFI 入口。[DWC 公共序列](../references/ddr54.md#dwc-ddrctl-cinit-common-sequences) |

多频组 2 的 `PWRCTL[11]=1`、`INITTMG0[31:30]=3` 对应跳过控制器自身例程，从自刷新状态启动，仍可由 PHY 完成训练。`RFSHCTL0[0]=1` 和 `DFIUPD0[31:30]=3` 是前置限制。收尾观测到恢复自动刷新，未在本次 ARM 直接写轨迹里看到与参考 CINIT 完全相同的 DFIUPD0 恢复动作。移植前查明当前芯片的实际状态和约束。

### 地址空间和单位

```text
B(ch)         = 0x0a100000 + ch * 0x400000
公共控制区      = B + 0x10000 + 组内偏移
地址映射区      = B + 0x30000 + 组内偏移
频点时序区      = B + F * 0x100000 + 组内偏移
PHY 物理字节地址 = 0x0a900000 + 2 * CSR 半字地址
IMEM / DMEM   = 0x0a9a0000 / 0x0a9b0000
```

例如 MSTR0 在 CH0 为 `0x0a110000`、CH1 为 `0x0a510000`。CSR `0x10048` 对应 `0x0a920090`。`DMEM+0x76` 使用字节偏移，不能再乘二。Boot0 文件偏移、ELF 函数内偏移、参数字节偏移、物理地址、CSR 字地址是五套坐标。

[本地 DDR54](../references/ddr54.md#readme) 为 `1.41a-lca02`，生成的实例启用 DDR4/DDR5，共用 CINIT 保留 LPDDR 条件逻辑。查寄存器先用 [实例表](../references/ddr54.md#registers) 和 [位域](../references/ddr54.md#fields)，再查 [通用 MemoryMapXml](../references/ddr54.md#memorymapxml) 的 LPDDR 分支，结合 [RTL 译码](../references/ddr54.md#dwc-ddrctl-apb-adrdec)。按 A733 回放观察到的访问步长折叠 CH、F 后，历史 LP5 基线的 83 个 DDRC 偏移中，60 个命中实例、22 个仅通用表命中。`0x5b8` 仍未命名，`mctl_com_set_channel_timing+0x92c` 在该处写 `0x147`。这份统计不覆盖整个 IP 或全部位定义。

## 3. PHY 复用了什么

[PHYInit 参考调度](../references/ddr54.md#dwc-ddrphy-phyinit-sequence) 与 [ARM 侧的 PHY 访问](../analysis/lp5_phy.csv) 可并排读。对照的公共阶段如下。

| 阶段 | V0.601 行为 |
| --- | --- |
| A、B | 平台负责电源、复位和时钟，输入来自参数区 |
| C | `ddrphy_phyinit_C_initPhyConfig` 与 `...PsLoop` 分别写公共和逐频点 CSR |
| D | `dwc_ddrphy_phyinit_D_loadIMEM` 选择 `lpddr4_*` 或 `lpddr5_*`。LP4 实体 51672 字节，LP5 为 64160，填充后写 64 KiB |
| E | `dwc_ddrphy_phyinit_E_setDfiClk` 操作 DFIMISC 和 SoC 时钟 |
| F | `lpddr5_phyinit_F_loadDMEM` 等把模板改为本轮频率、MR、Rank、训练序列。LP4 模板 220 字节、LP5 为 1334 |
| F 与 G 之间 | `mctl_phy_set_address_remapping` 和 `mctl_phy_set_data_remapping` 应用 CA/DQ 映射，基线每频点分别 14 和 32 次半字写 |
| G | `dwc_ddrphy_phyinit_G_execFW` 复位、放行、等待邮箱、应答、停机 |
| H 的职责 | 邮箱在 G 中处理，LP5 另有时序反馈和条件保存。没找到单独同名的 H 函数 |
| I | 逐频点和公共 PIE 装载。LP4 四组实体 1152/960/2202/2154 字节，LP5 为 4512/3696/2580/2532 字节 |
| J 的职责 | 控制器侧 DFI 握手和进入正常工作态 |

**PMIC** 是板上电源管理芯片。**PMU** 是 PHY 内运行训练固件的微控制器。**PIE** 是 PHY 初始化引擎的序列。IMEM 装程序，DMEM 提供数据与结果，PIE 和训练程序分别装载。`save_phy_2d_training_result` 的名称不足以证明执行了两遍完整训练。

G 的主机访问与 [DWC G_execFW](../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw) 高度对应。`0x0aaa0000=1` 后向 `0x0aaa0132` 写 `9 → 1 → 0`，轮询 `0x0aaa0008`，从 `0x0aaa0064/68` 取消息，用 `0x0aaa0062` 应答。固定组织样本首次回包 `0xff` 即失败。只有真实固件执行结果才能解释内部每阶段的采样、Vref 选点和训练质量。

## 4. 训练如何反过来影响控制器

本地 CINIT 的 [apply_training](../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) 在该参考版本只有日志和成功返回。A733 在 `mctl_channel_init` 调 PHY 成功之后，类型 9 走 `mctl_com_set_channel_timing_after_phy`。它读取反馈、比较部分字节、等队列状态、通过 SWCTL/SWSTAT 提交。类型 8 的对照路径跳过这两个每通道调用。

对历史双 Rank 组 2，仅在该函数读取指定半字时将模拟返回值改成 `0x0404`，其余条件不变。[九项差分](../analysis/feedback.csv) 显示以下因果关系。

| DMEM 字节偏移 | CH0/F0 受影响字段 | 计数变化 |
| --- | --- | --- |
| `+0x26` | `diff_rank_rd_gap` | 11 → 15 |
| `+0x28` | `rd2wr_dr / rd2wr / rd2wr_s` | 19 → 23、17 → 21、15 → 19 |
| `+0x2c` | `wr2rd_dr / wr2rd / wr2rd_s` | 34 → 38、18 → 22、13 → 17 |
| `+0x30` | `diff_rank_wr_gap / dfi_t_wrdata_delay` | 9 → 13、7 → 11 |

这些是注入值影响字段的实验证据。还原控制器时要保留这条反馈路径，固定上电写表覆盖不了它。建议保存每轮 G 退出后、下一次 F 之前的 DMEM，配对采集反馈函数前后的 DDRC 值。

## 5. DFI、DFS 和返回

1. 组 2 先开 `SWCTL=0`，`DFIMISC=0x11015 → 0x11035` 拉起 bit 5，提交后等 SWSTAT 与 DFISTAT。当硬件确认后清启动位，清 `PWRCTL[11]`，确认 STAT 正常，最终恢复自动刷新。实际端口状态需实测。
2. 启用 DFS 时，`dfs_cfg` 在 `0x0a021800` 起按 16 字节槽组织切换命令，另有 `0x0a021d00` 数据区。历史 LP5 75 条、固定 LP4 63 条、Rayson 单频 0 条。[命令表](../analysis/dfs.csv) 记录准备过程，不能解读成已经切频 75 次。
3. 成功路径按 TPR 保存 72 个 PHY 半字的低 7 位以及 MR14、MR15。详见 [训练结果布局](05-mr-tpr.md)。容量按 [几何或强制值](04-fex.md) 取得，随后在 `0x40000000` 和距其 `floor(min(MiB,4096)/2)` MiB 的位置各测 4096 个 32 位词，模式为 `0x01234567+i` 和 `0xfedcba98+i`。4 GiB 例子的第二处是 `0xc0000000`，每个窗口仅 16 KiB。
4. 返回 0 表示失败，公开 main 走 FEL。成功返回 MiB，Boot0 头 `dram_size` 非零还可覆盖。之后启用 MMU、堆，在相应路径[传递容量及 32 个词](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L161)，后续 [U-Boot](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board.c#L278) 接收。

## 6. 能还原到什么程度

PHYInit 的字母阶段、特有函数名、数组与邮箱操作是强对应证据。DDRC 侧主符号是全志 `mctl_*`，共用寄存器和 CINIT 次序也受硬件接口约束。现有证据支持还原 ARM 侧行为，无法据此认定采购的 IP 修订号、拷贝的源码比例、原厂 PMU 镜像版本或全部平台改写的动机。

优先复现可比较的模块。先固定单频、几何、板级映射和版本，核对 DDRC 首写与 SWCTL 事务。再还原逐频点 CSR、DMEM 和错误路径，补反馈、DFI 与保存。随后加入扫描、DFS 和不同颗粒。Boot0 的空间、PMIC 接口、SoC 时钟、SKU 选组和运行期策略都要求平台集成。若要独立替换训练固件，应另行验证其接口、代码来源和实板裕量。
