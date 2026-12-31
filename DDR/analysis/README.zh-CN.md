# A733 原厂 libdram 与 DWC DDR54 对照

[English](README.md) · [中文目录](../docs/zh-CN/README.md)

**结论**　全志 V0.601 将三件事放在同一个 ARM 可重定位目标文件中。ARM 代码按板级参数配置电压、时钟、双通道控制器和 PHY，把 LPDDR4 或 LPDDR5 固件装入 PHY 的微控制器，随后读取训练结果，修正控制器时序、完成 DFI 握手并生成运行期变频命令。移植时尤其要留意训练结束后从 PHY DMEM 到控制器的反馈。第 4 节给出了改变一个返回值就能复核的例子。

**证据边界**　分析对象为 [AW2501 libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram)，比较对象为 [Radxa libdram](https://github.com/radxa/allwinner-dramlib/blob/b1c31a940733da15a127be74dc9cb90bdd01a516/sun60iw2p1/spl_libdram/libdram) 和 DWC DDR54 参考实例。全文区分三类证据。

- **静态**来自 ELF 符号、重定位、Thumb 指令和启动镜像比对。函数加偏移相对于原函数入口。镜像偏移是文件偏移。
- **回放**来自 Unicorn 中执行的原厂 ARM 指令。用软件提供硬件就绪、PMU 应答和内存读写。文中所有电压均为程序请求，所有容量均为程序返回值。未驱动硬件，未运行 PHY 内部训练固件。
- **对照**来自 DWC 的实例表、通用 LPDDR 表和 CINIT。地址、位操作与时序相符时可判断接口兼容性。无法据此锁定 A733 实际采购的 IP 版本或所有可选项。

快速查阅 [实验结果](cases.csv) · [参数输入与回写](params.csv) · [控制器寄存器表](registers.csv) · [训练反馈实验](feedback.csv) · [原厂版本差异](versions.csv) · [社区配置表差异](community_table.csv) · [模拟串口输出](simulated.log)

## 1. 先确认这个库与真实 Boot0 的关系

[输入清单与 SHA-256](inputs.csv) 中有三个不同的版本字符串。AW2501 为 `V0.601`，Radxa 的另一个 ELF 为 `V0.6035`，dlan17 实际打包的 [ddr.bin](https://github.com/radxa-pkg/u-boot-dlan17/blob/b0091d2f63b8bc867a639d72862de253458de5ff/awbin/a733/ddr.bin) 为 `V0.6036`。下面的 ARM 端回放使用前两个 ELF。没有将第三个镜像当作第二个 ELF 执行。

V0.601 共 52 个带大小的函数符号。屏蔽 Thumb 调用、尾跳和绝对地址重定位各自的 4 字节后，SD、NAND、SPI NOR 三种普通 Boot0 分别唯一定位 46 个函数，UFS 定位 45 个。以 SD 为例，另外解码了两端都可唯一定位的 214 个直接分支，目标全部相符。太短、全被屏蔽、多处匹配或缺失的函数均未计入。未覆盖文件名含 `_lpddr5` 后缀的另一套镜像。

| SD Boot0 文件偏移 | V0.601 符号 | 核验用途 |
| --- | --- | --- |
| `0x2bdc` | `init_DRAM` | 入口。文件 `0x2c68` 的 BL 指向 `0x10a2c` |
| `0x10a2c` / `0x10754` | `mctl_core_init` / `mctl_channel_init` | 时钟与通道顶层 |
| `0xf18c` | `mctl_com_set_channel_timing` | PHY 之前的控制器时序 |
| `0xe840` / `0x8338` | `mctl_phy_init` / `dwc_ddrphy_phyinit_G_execFW` | 多频点训练和邮箱 |
| `0x101c0` | `mctl_com_set_channel_timing_after_phy` | 长度 980 字节，无重定位，整段匹配 |
| `0x47fc` | `mctl_dfi_init` | DFI 握手 |

两种内存各有 IMEM、DMEM、四个 PIE 数组。12 个数组逐字节完整出现在上述四种 Boot0 和 dlan17 的 `ddr.bin` 中。不同版本仍会改变 ARM 端配置逻辑。

| 类型 | IMEM 字节 | DMEM 模板字节 | PIE 1 / 2 / 3 / 4 字节 |
| --- | ---: | ---: | --- |
| LPDDR4 | 51,672 | 220 | 1,152 / 960 / 2,202 / 2,154 |
| LPDDR5 | 64,160 | 1,334 | 4,512 / 3,696 / 2,580 / 2,532 |

[各符号的匹配偏移](aw601_match.csv) · [分支目标复核](aw601_branches.csv) · [重定位引用](aw601_refs.csv) · [V0.6035 与 ddr.bin 对比](radxa6035_match.csv)

## 2. 从板级参数到控制器

[Boot0 入口](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c) 第 73–78 行有 FPGA 和非 FPGA 两个编译分支。公开 A733 默认配置走 FPGA，Radxa 普通预编译镜像中可定位到 `init_DRAM(0, buf)`。详见 [BSP 入口和选参实证](bsp_boot0/README.zh-CN.md)。回放按 [Cubie A7A 配置](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex) 中每组 32 个词的出现顺序构造输入。这里把 `[dram_para2]` 这个组名与组内 `dram_para2` 这个字段分开。参数偏移经访问指令、打印和单变量对照检查。没有执行打包工具或模拟板号选择。旧版 [dram_v1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/arch/dram_v1.h) 的结构与该库不同，不能拿它直接强转整个缓冲区。库还有超过 128 字节的访问，例如 `init_DRAM+0x46` 起的 LPDDR4 条件路径会写到 `buf+0xc8`。

| 相对 buf | 对应字段 | 对照结论 |
| --- | --- | --- |
| `0x00 / 0x04` | `dram_clk / dram_type` | 8 选 LPDDR4，9 选 LPDDR5。`dram_vol_set` 通过外部 PMIC 函数请求电压。基准 LP5 请求 dcdc7、eldo1 各 1080 mV 及 dcdc6 560 mV。LP4 样本请求 dcdc7 1100 mV、dcdc6 800 mV。仅说明两个参数样本。 |
| `0x18 / 0x1c` | `dram_para1 / dram_para2` | 几何、Rank、总线配置和容量。`para2[12]` 在样本中区分单、双 Rank。`para2[31]` 可指定容量。 |
| `0x60` | `dram_tpr2` | 每个字节低 5 位给出一个分频编码，P0 在最低字节。 |
| `0x6c` | `dram_tpr10` | 当字节偏移 `0x5c` 处的 32 位词最高位为 0 且本字段 bit 29 为 1 时，核心初始化后调用 `save_phy_2d_training_result`。bit 30 为 0 时清掉 bit 29。清 bit 29 的实验仍有四次 PMU 调用，不能把该位直接解释为训练总开关。 |
| `0x78` | `dram_tpr13` | bit 0 为 0 先自动探测，bit 2 选择多频点与 DFS，bit 6 决定主配置循环是否走第二通道。清 bit 6 后仍有部分函数访问 CH1。bit 14 置位会跳过 Rank 探测。 |

`init_DRAM+0x68` 调用电压设置，`+0x9c` 是可选探测，`+0x8c` 是正式核心初始化。`mctl_sys_init` 操作 PLL、MBUS、复位和时钟门控。`_ccm_set_pll_ddr_clk` 计算 `floor(clk/24)-1`，写入 `0x02002020` 的倍频字段并轮询 bit 28。1800 MHz 样本的编码为 `0x4a`。`mctl_channel_init` 再处理 `0x0a020010/14`、`0x07010250` 等 SoC 集成寄存器。

对每个通道，`mctl_com_set_bus_config → mctl_com_init` 设置主模式、ODT、地址映射、刷新、ZQ 和频点时序。`auto_cal_timing` 对样本使用的正数计算 `ceil(时间 × 频率 / 1000)`。LP5 基准的时序计算中可见 100、200、300、450 这四组频率参数。控制器时序先从 F3 写到 F0，之后的 PHY 训练使用另一顺序。

### DWC 地址怎样对应

本地 [资料说明](../references/ddr54.md#readme) 标识 `DWC_ddrctl_ddr54 1.41a-lca02`，该 RTL 实例启用 DDR4/DDR5。先用 [配置实例寄存器](../references/ddr54.md#registers) 和 [字段](../references/ddr54.md#fields) 查找，再以 [通用 MemoryMapXml.csv](../references/ddr54.md#memorymapxml) 核对 LPDDR 条件项。全志通道和频点步长从访问指令和重复写入推得，未沿用通用表的其他通道地址。

| 区域 | A733 地址换算 | 例子 |
| --- | --- | --- |
| 每通道公共寄存器 | `B = 0x0a100000 + ch × 0x400000`，再加 DWC CH0 偏移 | MSTR0 为 B+0x10000，分别为 `0x0a110000` 和 `0x0a510000` |
| 时序频点 | `B + f × 0x100000 + FREQ0 组内偏移` | CH0 的 DRAMSET1TMG0 在 `0x0a100000 / 0x0a200000 / 0x0a300000 / 0x0a400000` |
| 地址映射 | `B + 0x30000 + 组内偏移` | `0x0a130004` 对应 ADDRMAP1，`0x0a13001c` 对应 ADDRMAP7 |
| PHY | `0x0a900000 + 2 × CSR 字地址`，用 16 位总线访问 | IMEM `0x0a9a0000`，DMEM `0x0a9b0000`，APBONLY `0x0aaa0000` |

LP5 基准把通道和频点折叠后共有 **83 个控制器偏移**，60 个命中实例，22 个仅在通用表命中，`0x5b8` 在两者中均未命名。`mctl_com_set_channel_timing+0x92c` 在该处写 `0x147`，两通道四频点共八处。此统计不含 PHY、CCU、SoC 外围或 DFS 指令存储区，也不代表 82 个寄存器的每一个位都已确认。

## 3. ARM 与 PHY 微控制器各自负责什么

DWC [LPDDR 序列](../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) 第 561 行起依次配置控制器、执行 PHY 初始化、做后处理、启动 DFI。可与 [PHY 软件流程](../references/ddr54.md#dwc-ddrphy-phyinit-sequence) 第 66–180 行对照。以下为 V0.601 的实际 ARM 调用顺序。

1. `ddrphy_phyinit_C_initPhyConfig` 配公共 CSR，阶段 D 选择 LP4/LP5 IMEM。每次核心初始化装一次，写满 32,768 个半字，包含补零。固件实体长度见第 1 节。
2. 多频点时按 **P1 → P2 → P3 → P0** 处理。每个频点执行 C 的 PsLoop、E 切换 DFI 时钟、F 生成并写 DMEM、CA/DQ 重排、G 启动固件、I 配置该频点的 PIE。最后还会加载公共 PIE。基准每频点 CA 重排写 14 个半字，DQ 重排写 32 个半字。
3. E 阶段修改两路 DFIMISC 的 `[12:8]` 和 `0x02002c00` 的低 5 位。打印频率为 `floor(4 × dram_clk / (1 + ((tpr2 >> (8 × P)) & 31)))`。`0x11080503` 与 1800 配合得到 1200、800、400、1800 MHz。仅把 P1 的编码 5 改为 11，P1 变成 600 MHz。清 `tpr13[2]` 则只执行 P0，DFS 命令从 75 条变为 0。
4. F 阶段的 DMEM 模板还会被修订。基准启动 G 之前，DMEM 字节偏移 `+6` 的半字按训练顺序为 2400、1600、1600、3600。两个 F 函数开头均把该参数下限限定到 1600，所以打印的 400 MHz 不会得到 800。见 [各频点 DMEM 差异](dmem_deltas.csv)，这里只比较 PMU 启动前的 ARM 写入。
5. G 阶段将 `0x0aaa0000` 置 1，向 `0x0aaa0132` 写 `9 → 1 → 0`，对应复位和停机控制。轮询 `0x0aaa0008`，读取 `0x0aaa0064 / 68` 合成 32 位返回码，经 `0x0aaa0062` 应答并再次停机。`mctl_phy_init` 比较完整返回码与 7。给固定参数样本首次回包 `0xff`，ARM 返回 0，未进入 DFI。自动探测路径则可尝试另一 Rank 配置。

地址依据为 [PHY CSR 常量](../references/ddr54.md#dwc-ddrphy-csr-all-cdefines) 第 8、50、413、423、430、438、1009、18069 行和 [G_execFW](../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw) 第 46–59 行。`tAPBONLY=0xd0000`、`MicroReset=0x99` 按半字换算恰好落在 `0x0aaa0132`。这些匹配支持同系列主机接口。PMU 内部如何扫眼、选 Vref 或调整抽头，需靠对应固件证据或实测，不能由社区 PMU 源码直接推定。

## 4. 实验重点　PHY 返回值怎样改变控制器

`mctl_channel_init+0x116` 调用 PHY。成功后，内存类型 9 会在 `+0x126`、双通道时再在 `+0x132` 调用 `mctl_com_set_channel_timing_after_phy`。该函数从 DMEM 读取多个半字，比较字节并取较大值，等待 OPCTRLCAM 的 `[26:25]` 和 `[29:28]` 均为 3，借助 SWCTL/SWSTAT 更新时序。类型 8 跳过这两个调用。

下面每行单独重放一次。仅在这个后处理函数读取指定半字时，将其从 `0x0000` 改成 `0x0404`。表中为 CH0 变化，字段名取自 DWC 通用表，单位为字段计数。未将注入值当作真实的 PHY 测量值。

| 模拟返回地址 | 受影响的字段 | 数值变化 |
| --- | --- | --- |
| `0x0a9b0026` | RANKTMG0.diff_rank_rd_gap | 11 → 15 |
| `0x0a9b0028` | RANKTMG1.rd2wr_dr、DRAMSET1TMG2.rd2wr、DRAMSET1TMG24.rd2wr_s | 19 → 23、17 → 21、15 → 19 |
| `0x0a9b002c` | RANKTMG1.wr2rd_dr、DRAMSET1TMG2.wr2rd、DRAMSET1TMG9.wr2rd_s | 34 → 38、18 → 22、13 → 17 |
| `0x0a9b0030` | RANKTMG0.diff_rank_wr_gap、DFITMG1.dfi_t_wrdata_delay | 9 → 13、7 → 11 |

例如最后一组，`0x0a100d04` 从 `0x0000090b` 变为 `0x00000d0b`，`0x0a100584` 从 `0x00070303` 变为 `0x000b0303`。这是由输入改变引起的输出差异。无需假设固件内部算法，就能判断照抄一份固定寄存器表会丢失这条反馈路径。[九处完整差分](feedback.csv)

## 5. DFI、变频、保存和容量

**进入工作态。** 对照 [DWC 通用序列](../references/ddr54.md#dwc-ddrctl-cinit-common-sequences) 第 121–220 行。V0.601 的 `mctl_dfi_init` 按步骤遍历通道。下面列出基准 CH0 关键写值，完整访问顺序在 [lp5_mmio.csv](lp5_mmio.csv) 中按函数名筛选。

| 步骤 | 访问及含义 |
| --- | --- |
| 提交启动 | `SWCTL 0x0a110c80 ← 0`，`DFIMISC 0x0a110510 ← 0x11015 → 0x11035`，再写 `SWCTL ← 1`。bit 5 是 dfi_init_start。 |
| 确认 | 轮询 `SWSTAT 0x0a110c84[0]` 和 `DFISTAT 0x0a110514[0]`。中途另有 `0x07010250` 的 SoC 操作。 |
| 进入正常态 | 再开 SWCTL 更新窗口，清 dfi_init_start，清 `PWRCTL 0x0a110180[11]`，检查 `STAT 0x0a110014` 的 `[5:4]==0`、`[1:0]==1`。 |
| 结束 | DFIMISC 变为 `0x11014` 并提交。`mctl_com_set_controller_after_phy` 再清 `RFSHCTL0[0]` 恢复自动刷新，写 DFIMISC 为 `0x15014`。 |

**DFS。** `dfs_cfg` 组织控制器读写、状态检查、MR 操作和切频步骤。LP5 样本调用 `dfs_cmd_cfg` 75 次，在 `0x0a021800` 起每 16 字节存一条的前三个词，另有 `0x0a021d00` 起的数据。LP4 固定参数样本为 63 条。它们是准备给硬件的命令，不能当作当场执行了 75 次切频。[命令入口参数](dfs.csv)

**训练保存。** LP5 基准里 `save_phy_2d_training_result` 读 72 个 PHY 半字，还经 `lp5_sw_mr_wr` 切换 MR16，按通道和 Rank 读取 MR14、MR15，再写回 MR16。`dram_tpr10` 从 `0xb25f0000` 变为 `0x925f0000`。具体训练数据在模拟环境中无物理意义。

**容量探测。** 固定参数路径依据几何计算容量。`DRAMC_get_dram_size` 将 `para1[3:0]、[11:4]、[13:12]、[15:14]` 与 `para2[15:12]` 相加得到 S。若 `para2` 低半字节非零且 `tpr13[6]` 清零，指数为 S−19，其余为 S−18。以 2 的该次方得到 MiB。`tpr13[18:16]` 非零且 `para2[31:30] != 2` 时再取 3/4。`init_DRAM` 遇到 `para2[31]=1` 直接取 `[30:16]`。基准为 8192 MiB，单独置 `tpr13[16]` 后得到 6144，改 `para2=0x90001001` 后返回 4096 并跳过容量函数。

**自动探测。** LP4 的 `[dram_para10]` 原值 `tpr13=0x64`。为检验失败回退，模拟首次双 Rank 训练失败，后续给成功，并仅在 `auto_scan_dram_size` 读基址偏移 `0x1000` 和 `0x08000000` 的 64 字节窗口时模拟地址别名。由此观察到五次核心初始化，依次是双 Rank、单 Rank、两次试探几何、最终多频点初始化。探测期间暂时清 bit 2。结果 `para1=0x30fa`、`para2=0x04000001`、`tpr13=0x6067`，返回 1024 MiB。这是有意构造的测试，不能证明任何实板的容量。另一个 `lp4_fixed` 案例人为置 bit 0，专用于同 Rank 对比。[每次进入核心时的参数](core_entries.csv)

**末尾自检。** `dramc_simple_wr_test` 写两个窗口，每处 4096 个 32 位字，即 16 KiB，模式为 `0x01234567+i` 和 `0xfedcba98+i`。第一处从 `0x40000000` 开始，第二处偏移为 `floor(min(容量MiB,4096)/2) MiB`。8 GiB 样本对应 `0xc0000000`。该测试只能检查这两个窗口。失败返回 0，成功返回 MiB。

## 6. 与社区版本和另一版原厂库的差异

1. **移植优先核对 MSTR0。** [通用表](../references/ddr54.md#memorymapxml) 第 11、23、32 行将 LPDDR5、LPDDR4 分别放在 bit 3、1，将突发长度放在 `[20:16]`。V0.601 的 `.rodata+0x144 / +0x148` 为 `0x00080002 / 0x00080008`，加同一 Rank 和位宽配置后实写 `0x03081002 / 0x03081008`。两者 bit 19 都是 1，对应 BL16。社区 [LPDDR5 驱动](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c) 第 31、1068、1332 行以 bit 19 判型，在原厂 LP4 配置上会误判。[LPDDR4 实验分支](https://github.com/InfernoEmbedded/u-boot/blob/f41438a553e2a707dcc14b8e1247917171f75871/arch/arm/mach-sunxi/dram_sun60i_a733.c) 第 332–335 行还会主动清掉 bit 19，导致原表的 `0x03081002` 变成 `0x03001002`。建议按 bit 3/1 判型并保持 BL 字段，再验证实板。没有修改这些仓库。
2. **核对命名与偏移。** 社区宏 `UMCTL2_DERATEINT_OFFSET=0xc9c` 指向 `0x0a110c9c`。DWC 两张表和原厂 `mctl_com_set_controller_odt` 都将其指向 ODTMAP。双 Rank 写 `0x303`，单 Rank 写 `1`。通用表的 DERATEINT 对应 FREQ 组 `0xb00`。此处是命名差异，不能仅凭宏名认定写值有错。
3. **社区 LP5 表。** [dram_umctl2_ch_regs](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h) 的 79 个不同地址与 V0.601 基准的首次写值比较，69 项相同，10 项不同，另有 7 个重复表项。差异集中于 ADDRMAP、DRAMSET1TMG、RANKTMG 和 DFITMG。该对照比较原始常量和首次写值，未执行社区代码的 Rank、容量修正。参考板和颗粒不同，差异本身不能证明错误。[逐项比较](community_table.csv)
4. **原厂 V0.6035。** 同一组 LP5 输入下，CH0 写序列有 9 个物理地址不同，包括四组 RFSHSET1TMG1、四个地址映射寄存器和 RFSHMOD0。V0.6035 写 `0x0a110200=0x387`，按 LPDDR 通用表 bit 8 表示 per-bank refresh。F0 的 `0x0a100604` 从 `0x00ab00ab` 改成 `0x00ab0056`。不能把这些差分直接套给 V0.6036。[版本差异](versions.csv)

## 7. 复核和重跑

从 `DDR/` 按[复现指南](../docs/archive/08-replay.md)准备输入并运行 `python -B docs/tools/check.py --history`。寄存器名和定位行号取自[历史注释](../references/observed.csv)。脚本在独立临时目录重建报告。

- [verify.py](verify.py) 做静态匹配和已定位分支核验。[trace.py](trace.py) 将原始对象与最小桩函数、libgcc 链接到临时地址，只在 Unicorn 中执行 ARM 代码。延时与外部电源调用不施加真实效果。模拟 PLL 锁定、队列清空、SWSTAT 应答、DFISTAT、正常模式、MR 完成和 PMU 邮箱。其余 MMIO 使用初始为零的内存回读，不能代表硬件复位值。没有执行 ARC 指令、真实 MR 读取、信号训练或板上压力测试。
- [lp5_calls.csv](lp5_calls.csv) 是函数入口寄存器快照，未使用的参数寄存器可能含旧值。[lp5_mmio.csv](lp5_mmio.csv) 保留控制器、SoC、PHY 邮箱和关键反馈访问，按 `seq` 排序，`fn_offset` 是 Thumb 函数内偏移，`simulated_input` 标记人工应答。大量 PHY 写入按函数和最近频点汇总到 [lp5_phy.csv](lp5_phy.csv)。`last_pstate` 只代表最近进入的 PHY 频点。固定 LP4、自动扫描和另一版库对应 `lp4_fixed_*`、`lp4_scan_*`、`radxa_*`。
- 若可取得实板跟踪，最有价值的是在每轮 PMU 返回后、下一次装载前保存 DMEM，在 `mctl_com_set_channel_timing_after_phy` 前后抓取第 4 节所列寄存器，再与同一板号、同一参数组和版本的串口记录核对。这样可以填补本次回放中人为提供的训练结果。
