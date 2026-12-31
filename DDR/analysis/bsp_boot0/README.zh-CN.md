# A733 BSP 从 Boot0 到 DRAM 可用

[English](README.md) · [中文目录](../../docs/zh-CN/README.md)

从 [boot0_main.c 第 73–85 行](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73) 读起。本文只跟踪 AW2501 的 Boot0、板级库和 `sun60iw2p1` 的 `libdram V0.601`，到 Boot0 使用返回容量为止。以 Cubie A7A 普通 SD 镜像为主，另核对 NAND、SPI NOR 和 UFS 入口。未覆盖带 `_lpddr5` 后缀的另一套镜像。

**要看 Radxa 常规镜像的 LPDDR 初始化，先跟普通 SD 镜像中 `0x170c6 → 0x2bdc` 这条调用。** 公开 `spl-pub` 默认选 FPGA 分支。Radxa 常规镜像目标用预编译 Boot0，里面有与 V0.601 相匹配的 `init_DRAM(0, buf)`。两边有同名函数，实现在不同的目标文件里。

[入口分支](#entry) · [选组和缓存](#params) · [调用树](#calls) · [DDRC](#ddrc) · [PHYInit](#phy) · [差分实验](#experiments) · [交还 Boot0](#return) · [V881 对照](#v881) · [复核方法](#verify)

**全志用了哪些 Synopsys 内容？**

| 层次 | A733 上能确认的行为 | 能在 DDR54 中核对到什么 |
| --- | --- | --- |
| 控制器 DDRC | 编程主模式、地址映射、多组频点时序、ODT、刷新、ZQ、DFI 及准动态更新 | 寄存器布局和操作顺序与 DWC DDRCTL 的通用 LPDDR CINIT 高度对应。83 个归一化偏移中 60 个能定位到本地实例，22 个只在通用表中找到 |
| PHY 主机软件 | V0.601 保留 `ddrphy_phyinit_*`、`dwc_ddrphy_phyinit_*` 和 `lpddr[45]_phyinit_*` 函数，按频点配置、装载固件、执行、处理结果和装载 PIE | PHYInit 的 C、D、E、F、G、I 阶段能在符号和访问中辨认。A、B、E、J 有平台接入工作，H 的功能分散在全志流程中 |
| PHY 内的程序和数据 | LPDDR4、LPDDR5 各有一套 IMEM、DMEM 模板及 4 个 PIE 数组，12 段均能在普通镜像中逐字节定位 | 对上了装载模型、半字寻址、复位与邮箱接口。工作区缺少对应的 Synopsys LPDDR4/5 原版镜像，无法认定固件版本或谁修改了哪些字节 |
| 平台集成与策略 | 选参、参数缓存、PMIC、PLL、总线复位、板级线序、探测、训练结果回填、DFS、容量、自检 | 全志 BSP 确实实现了这些行为。可区分平台职责与 IP 接口，单凭二进制无法逐行判定代码作者 |

[DDR54 资料说明](../../references/ddr54.md#readme) 标注 `DWC_ddrctl_ddr54 1.41a-lca02`。其生成的 RTL 针对 DDR4/DDR5，共用 CINIT 保留 LPDDR 条件分支，PHY 参考软件也有协议差异。本文的“对应”指有寄存器、流程或二进制证据，不能由此锁定 A733 的 IP 修订号、配置选项或源码复用比例。

**证据如何读**　文件偏移用于未打包的预编译 Boot0，`函数+偏移` 用于 ELF，`0x0a…` 等寄存器地址按 A733 物理地址写。回放在 Unicorn 中执行 ARM 指令，硬件就绪、GPIO、ADC、存储、PMU 邮箱等由软件提供。未接板，未运行 PHY 微控制器中的固件，也未模拟信号质量。下文将 PHY 训练微控制器称为 PMU，电源管理芯片称为 PMIC。

[入口指令和哈希](entry_evidence.txt) · [选参回放](parameter_source.csv) · [参数差分](parameter_effects.csv) · [逐寄存器对照](ddrc_crosswalk.csv) · [复核脚本](verify_bsp.py)

<a id="entry"></a>

## 1. 先拆开宏分支和镜像来源

```c
sunxi_bootparam_load();
#ifdef FPGA_PLATFORM
    dram_size = sunxi_fpga_dram_init((void *)sunxi_bootparam_get_dram_buf());
#else
    dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
#endif
```

`#ifdef` 由编译器预处理决定。控制器在运行时不会在这两行间二选一。`main` 忽略 `sunxi_bootparam_load()` 的返回值，继续取指针。两条路径都把返回值当作 MiB，0 进入失败分支。

### 1.1 公开 spl-pub 的 FPGA 路径

- [common.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L44) 设 `CFG_FPGA_PLATFORM=y` 和 `CFG_SUNXI_FPGA_BTIFILE_INIT_DRAM=y`。经 [checkconf.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/mk/checkconf.mk#L24) 生成配置，[common.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/common.h#L29) 将前者转成 `FPGA_PLATFORM`。[sun60iw2p1.h 第 11 行](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/configs/sun60iw2p1.h#L11) 还直接定义了同一个宏，只改一个地方可能仍走 FPGA。
- [nboot/Makefile](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/Makefile#L62) 的 MMC 目标选 [libsun60iw2p1_sdcard.a](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/libsun60iw2p1_sdcard.a)。这个文件实际是 ARM ELF 可重定位对象。其中 `sunxi_bootparam_load` 为弱符号，直接返回 0，`sunxi_bootparam_get_dram_buf` 的弱实现返回 `BT0_head+0x38`。最终链接时强符号可替换弱实现。
- `sunxi_fpga_dram_init` 先调 `sunxi_fpga_bitfile_init_dram`，返回正数即结束。其余情况转入 `mctl_init`。

| `0x03000024[14]` | 板级库的动作 | 返回给 Boot0 |
| --- | --- | --- |
| 1，日志含 `xilinx mig` | 向 `0x02002c0c / 0x0a020010 / 0x02071008` 分别写 `0xffffffff / 0x204 / 2` | 固定 2048 MiB |
| 0，日志含 `r3p5` | 内层返回 −1，外层转入 `mctl_init`。栈上建立以 1080、3 开头的参数，执行 `auto_set_dram_para → mctl_sys_init → chan_init(0) → mctl_soft_training` | 固定 1024 MiB，软训练失败打印后也会走到该返回值 |

软训练改 `0x0a05300c`，遍历 4 × 16 组设置，在 `0x40000000` 处用 64 个字循环填充 1024 个字并读回比较。该对象中另一个叫 `init_DRAM` 的函数仅 **18 字节**，调 `mctl_sys_init` 和 `chan_init(0)` 后显式返回 0。单纯删掉 FPGA 宏并不能得到下文 **308 字节**的 V0.601 入口。

### 1.2 Radxa 常规打包和实际调用

[Makefile.local 第 79–107 行](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79) 先把 FEX 转成 `sys_config.bin`，复制 [预编译 SD Boot0](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)，再用 `update_boot0` 和 `update_chip` 更新。A7Z 也有对应目标。[第 164 行](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L164) 另列源码构建目标。公开配置的运行地址是 `0x44000`，普通 SD 模板头中为 `0x47000`。下表使用文件偏移，避免混用两套基址。

| 普通镜像 | 调用指令 BL → `init_DRAM` | 唯一匹配的函数 / 52 | 目标一致的已复核分支 | 完整数组 |
| --- | --- | ---: | ---: | ---: |
| SD | `0x170c6 → 0x2bdc` | 46 | 214 | 12 |
| NAND | `0x15728 → 0x2c34` | 46 | 214 | 12 |
| SPI NOR | `0x15ca0 → 0x2bbc` | 46 | 214 | 12 |
| UFS | `0x16f86 → 0x2bf0` | 45 | 206 | 12 |

SD 中 `0x170ba` 调加载函数，`0x170be` 调取地址函数，`0x170c2` 把返回的指针放入 `r1`，`0x170c4` 令 `r0=0`，`0x170c6` 调库入口，`0x170cc` 检查结果。前两个名称由调用点和行为推断。`init_DRAM` 来自 [V0.601 ELF](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram) 的符号匹配。只屏蔽已知重定位处的 4 字节，再独立解码能定位两端的调用和尾跳。过短、多处匹配、缺失的函数均不计入唯一命中。[逐符号结果](../aw601_match.csv) · [分支核验](../aw601_branches.csv)

<a id="params"></a>

## 2. buf 里是哪组参数

这是读 `boot0_head.c` 最容易漏掉的一步。**板级选中的头部参数还要经过 bootparam 加载，才成为传给 `init_DRAM` 的输入。**

1. **模板。** [boot0_head.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_head.c#L56) 初始化参数区，行 84–90 放扩展头版本及标识。[private_boot0.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46) 定义主组 `dram_para[32]`。SD 原始模板 `+0x38` 处 128 字节全零，`+0x340 / +0x348` 是 `dram1.0 / DRAM.ext`。实际板级数值来自打包配置。
2. **选组。** [A7A FEX](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L108) 设 `select_mode=3`、`gpadc_channel=1` 和 PH16、PH17。普通 SD 中 `0x17058 → 0x1fac` 的板级初始化在 `0x2008` 调 `0x42e8`。头部 `+0x94` 最高位为 1 时跳过选择，否则检查 `DRAM.ext`。模式 3 下，先用 8 个 ADC 参考值的相邻中点分成 0–7 档，再取第一个有效 GPIO 的电平作为高位，组号为 `档号 + 8 × 电平`。非零组 n 从 `头部+0x374+(n−1)×0x80` 复制 128 字节到 `头部+0x38`，候选首字为 0 则保留默认组。这描述该 SD 的 `dram1.0` 实现，FEX 注释中的两路 IO 组合规则不能直接代替这段代码。
3. **加载和校验。** `0x2ab4` 读取 4 个 512 字节块到 `0x82ca8`，依次检查 `bootpara` 标记、保存的 Boot0 校验值、整个参数块校验和及 `+0x600` 的 4 个芯片 ID 字。全部通过则保留已存的 DDR 内容。失败时清空 2048 字节，`0x2b0e–0x2b14` 将 `0x47038` 的 128 字节复制到 `0x830a8`，并填标记、传递标志、Boot0 校验值和芯片 ID。[结构定义](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L17)
4. **取指针。** `0x2aa8` 返回 `0x830a8 = 0x82ca8 + 0x400`。`ddr_info` 有 512 字节，`boot_dram_info_t` 为 96 个 32 位词再加保留区。前 32 词是基础参数，后面还有训练结果。仅给库分配 128 字节会漏掉后续访问。

**直接执行 SD 镜像中的选组、加载和取指针函数**，用 FEX 数值构造内存中的头部，用模拟 GPIO、ADC 返回值和参数块，得到 [9 次回放结果](parameter_source.csv)。下表摘录关键组合。未用打包工具生成生产镜像，也没有测量任何实际板号。

| 模拟 ADC 返回值 | GPIO0 / GPIO1 | 头部选中 | 模拟存储区 | `buf` 实际内容 |
| ---: | --- | --- | --- | --- |
| 608 | 0 / 0 或 0 / 1 | 组 2 | 空 | 组 2，LPDDR5，1800 |
| 608 | 1 / 0 或 1 / 1 | 组 10 | 空 | 组 10，LPDDR4，1800 |
| 1315 | 0 / 0 | 组 5 缺失，回默认组 | 空 | 默认组，LPDDR5，2400 |
| 608 | 0 / 0 | 组 2 | 校验通过，含组 1 | 组 1，LPDDR5，2400 |
| 608 | 0 / 0 | 组 2 | 分别模拟 Boot0 不符、芯片 ID 不符、校验失败 | 均回到组 2 |

因此只改 FEX 后看到旧频率，值得先核对打包结果、选组日志和最终 `buf`。能通过校验的已存参数有优先权，Boot0 校验值变化也会令旧块失效。

<a id="calls"></a>

## 3. init_DRAM 在 ARM 上做了什么

下面按 [组 2](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192) 的 LPDDR5 路径展开。`[dram_para2]` 是 FEX 组名，组内的 `dram_para2` 是位于 `buf+0x1c` 的字段。此例 `dram_clk=1800`、`dram_type=9`、`para1=0xa10a`、`para2=0x1001`、`tpr2=0x11080503`、`tpr13=0x65`。其他板级输入可以改变下面的分支。

```text
init_DRAM(0, buf)                                      SD 0x2bdc
 ├─ 设置 SoC 控制位，按需准备 LP4 扩展参数
 ├─ dram_vol_set                                       +0x68
 ├─ 若 tpr13[0] = 0，auto_scan_dram_config              +0x9c
 │   ├─ auto_scan_dram_rank_width        可多次执行 mctl_core_init
 │   └─ auto_scan_dram_size              可多次执行 mctl_core_init
 ├─ mctl_core_init                                      +0x8c，SD 0x10a2c
 │   ├─ mctl_sys_init → _ccm_set_pll_ddr_clk
 │   └─ mctl_channel_init                              SD 0x10754
 │       ├─ CH0，再按配置处理 CH1
 │       │   ├─ mctl_com_set_bus_config
 │       │   └─ mctl_com_init → config、ODT、地址映射、时序
 │       ├─ mctl_phy_init                              SD 0xe840
 │       ├─ LP5 按通道调 mctl_com_set_channel_timing_after_phy
 │       ├─ mctl_dfi_init                              SD 0x47fc
 │       ├─ mctl_com_set_controller_after_phy
 │       └─ 按条件执行 dfs_cfg
 ├─ 按条件执行 save_phy_2d_training_result              +0xb4
 ├─ 读取指定容量或调用 DRAMC_get_dram_size             +0xfa
 ├─ dramc_simple_wr_test                               +0xec
 └─ 返回 MiB 或 0
```

函数内偏移不代表执行先后，探测分支成功会跳回正式初始化。[静态调用位置](../aw601_refs.csv) · [LP5 实际回放顺序](../lp5_calls.csv) · [基础参数输入及回写](../params.csv)

**电源和时钟。** 入口先置 `0x03000160[8]` 并清 `0x03000168[7:0]`。LPDDR4 在 `tpr1[31]=0` 且 `tpr10[29]=0` 时，把 `tpr6` 低 7 位复制填入扩展区，并用 `mr14` 低字节填 `buf+0xc8`。`dram_vol_set` 经 `set_ddr_voltage_ext` 请求电压，组 2 对 dcdc7、eldo1 各请求 1080 mV，对 dcdc6 请求 560 mV。这些数值只说明此配置的请求。每次核心初始化由 `mctl_sys_init` 负责复位、门控和总线，调用平台 SMC 处理，再配 DDR PLL。1800 样本在 `0x02002020` 使用倍频编码 `floor(1800/24)−1 = 0x4a` 并等 bit 28 锁定。时钟、MBUS、PMIC 由 SoC 侧处理。

**探测与训练分开看。** `tpr13` 位于 `buf+0x78`。bit 0 为 1 跳过几何探测，仍可正常运行训练固件。bit 2 控制多频点和 DFS，bit 6 影响主循环是否配置 CH1，清除它后个别逻辑仍访问 CH1。bit 14 置位可跳过 Rank 探测。组 2 用 `0x65`，核心只进一次。[组 10](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L297) 为 LPDDR4、`0x64`，进入扫描。模拟双 Rank 首次失败、单 Rank 成功并提供两处地址别名时，观察到两次 Rank 尝试、两次几何试探、一次最终初始化。探测时临时关闭多频点。具体次数随硬件应答变化。[每次进入核心的参数](../core_entries.csv)

<a id="ddrc"></a>

## 4. 控制器怎样对应 DWC CINIT

在 [DWC LPDDR 初始化入口](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) 对照 `mctl_channel_init`。全志将部分 `pre_phyinit` 动作合并进通道配置，训练反馈和最终的 DFI 切换则由不同函数处理。

| DDR54 参考动作 | A733 对应函数 | 可复核的 CH0 访问或差异 |
| --- | --- | --- |
| `seq_pwr_on_rst`、`seq_initialize_ctrl_regs` | `mctl_sys_init`、`mctl_com_set_bus_config`、`mctl_com_init` | 先设置 SoC 侧复位和接口，再写 DDRC。`MSTR0 @ 0x0a110000` 组 2 为 `0x03081008`，同 Rank 的 LP4 对照为 `0x03081002`。通用表的 bit 3/1 分别是 LP5/LP4，`[20:16]` 是突发长度编码 |
| 组织 Rank、地址、ODT | 同前缀 mctl_com_set_controller_ 的 `config`、`odt`、`address_map` | `ODTMAP @ 0x0a110c9c = 0x303`，`ADDRMAP1 @ 0x0a130004 = 0x3f18`。控制器的 Rank 端接映射和 PHY 电气强度分别配置 |
| 多频点时序及刷新 | `mctl_com_set_channel_timing`、`auto_cal_timing` | CH0、CH1 各按 F3 → F2 → F1 → F0 写 `DRAMSET1TMG*`、`RANKTMG*`、`DFITMG*`、`RFSH*`、`ZQ*` 等。部分时序通过时间与频率乘积向上取整 |
| `seq_set_skip_dram_init` 和软件自刷新 | `mctl_com_init`、`mctl_com_set_channel_timing` | `PWRCTL[11]=1`，`INITTMG0 @ 0x0a110d00 = 0xc00100db`，`[31:30]=3`。固定 LP4 对照写 `0xc001036f`，最高两位相同 |
| [pre_phyinit](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) | `mctl_com_init` 在启动 PHY 前的操作 | `RFSHCTL0[0]=1` 暂禁自动刷新，`DFIUPD0[31:30]=3` 限制自动更新，`DFIMISC` 在 SWCTL 窗口里经 `0x10004 → 0x10014` 释放 `dfi_reset_n` |
| `phyinit → post_phyinit → seq_dfi_initialization` | `mctl_phy_init → *_timing_after_phy → mctl_dfi_init` | LP5 用训练返回值更新时序。随后握手、退出软件自刷新、检查正常态，详见第 5、6 节 |
| 恢复工作态设置 | `mctl_com_set_controller_after_phy` | 重新开放自动刷新。参考 CINIT 第 652 行后还恢复 `DFIUPD0`，本次 ARM 直接 MMIO 记录中未见同样的写回，不能照搬参考代码的尾部操作 |

**为什么已经设了 `skip_dram_init`，后面还在训练？** [通用寄存器表第 3806 行](../../references/ddr54.md#memorymapxml) 将 `INITTMG0[31:30]=11b` 定义为跳过控制器自己的上电初始化例程并从自刷新状态启动。DWC 参考代码在使用 PHY 训练时正好选 3，跳过 PHY 训练时选 1，后者才调用单独的 LPDDR4/5 手动初始化序列。[CINIT 分支](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) 中可以核对这个条件。A733 的设置和后续 PMU 调用符合前一种分工。具体颗粒复位、MR 命令、ZQ 等在线上的先后仍需相应固件跟踪。

**地址换算。** 通道基址 `B = 0x0a100000 + ch × 0x400000`。公共控制区从 `B+0x10000` 起，地址映射从 `B+0x30000` 起，频点时序为 `B + f × 0x100000 + 组内偏移`。步长来自 A733 访问。统计时折回 CH0 / F0，不能直接套用本地实例的其他通道步长。

[83 行逐寄存器对应表](ddrc_crosswalk.csv) 给出 A733 写入函数、指令偏移、示例值、`mmio_seq`、[RTL APB 译码](../../references/ddr54.md#dwc-ddrctl-apb-adrdec)、[CINIT 编程位置](../../references/ddr54.md#dwc-ddrctl-cinit-prgm-regb-ddrc) 和 [通用表](../../references/ddr54.md#memorymapxml) 行号。例如 `MSTR0` 对应 RTL 第 599 行，`RANKTMG0` 对应第 1160 行及 [FREQ 编程第 2645 行](../../references/ddr54.md#dwc-ddrctl-cinit-prgm-regb-freq)。仅通用表命中的例子有 `DFITMG4/5`、`DQSOSCCTL0`。唯一两表皆未命名的 `0x5b8` 由 `mctl_com_set_channel_timing+0x92c` 写入 `0x147`，共两通道四频点。该 83 项统计只包含本次 LP5 路径涉及的控制器偏移。

<a id="phy"></a>

## 5. PHYInit 的哪些步骤进了 libdram

把 [DWC PHYInit 参考序列](../../references/ddr54.md#dwc-ddrphy-phyinit-sequence) 和 [LP5 主机调用记录](../lp5_calls.csv) 并排看。DWC 目录名是 `ddr5`，这里只对照公共流程和能核实的 CSR，LPDDR 专用消息块按 A733 实际字节解释。

| 参考步骤 | A733 中的实际落点 | 对应程度 |
| --- | --- | --- |
| 输入、A 电源、B 时钟和复位 | `buf`、`dram_vol_set`、`mctl_sys_init`、`mctl_channel_init` | 平台接入职责。参考软件将 A/B 留给 `userCustom` |
| C 配置 PHY | `ddrphy_phyinit_C_initPhyConfig` 和 `...PsLoop` | 公共 CSR 一次，另有每频点配置。LP5 基准分别写 45 和每轮 1566 个半字 |
| D 装 IMEM | `dwc_ddrphy_phyinit_D_loadIMEM → lpddr5_phyinit_D_loadIMEM`，LP4 有对应函数 | 选协议，指令装到 `0x0a9a0000`，补零后共 64 KiB。每次核心初始化一次 |
| E 切 DFI 时钟 | `dwc_ddrphy_phyinit_E_setDfiClk` | 参考的 `userCustom_E` 在这里落到两路 `DFIMISC[12:8]` 和 SoC `0x02002c00[4:0]` |
| F 装 DMEM | `dwc_ddrphy_phyinit_F_loadDMEM → lpddr5_phyinit_F_loadDMEM` 等 | 以协议模板生成当前频点的输入消息块，装到 `0x0a9b0000`，包含频率、MR 等 |
| 板级线序 | `mctl_phy_set_address_remapping`、`mctl_phy_set_data_remapping` | 在 F 与 G 之间重排 CA 和 DQ，每频点各写 14 和 32 个半字 |
| G 执行固件 | `dwc_ddrphy_phyinit_G_execFW` | 复位、启动、收邮箱应答、再停机。普通 SD 中在 `0x8338` |
| H 读取结果 | 邮箱由 G 处理，LP5 随后由 `mctl_com_set_channel_timing_after_phy` 读 DMEM，另有条件保存 | 未找到独立同名 `H_readMsgBlock`。不能假设每轮都有与参考代码相同的 H 调用 |
| I 装 PIE | `dwc_ddrphy_phyinit_I_loadPIEImagePsLoop` 及 `ddrphy_phyinit_I_loadPIEImage` | 每个成功频点装载对应配置，末尾再装公共部分。PIE 是 PHY 初始化引擎的序列，与 PMU 训练指令分开 |
| J 进入正常工作态 | `mctl_dfi_init` 和控制器收尾 | 职责与参考 `userCustom_J_enterMissionMode` 相符，执行位置在控制器侧 |

**执行顺序。** `mctl_phy_init` 先公共 C、D，再按 **P1 → P2 → P3 → P0** 循环做 C 的分频点部分 → E → F → CA/DQ 重排 → G → 分频点 I，最后公共 I。整套 PHY 按频点调用，双通道样本共 4 次 G。清 `tpr13[2]` 后只跑 P0。参考序列还列了可选的第二轮 2D 训练，A733 基准只观察到 1 次 D、4 次 G，不能由 `save_phy_2d_training_result` 的名字推断又完整执行了一轮。[PHY 访问统计](../lp5_phy.csv) · [条件实验](../cases.csv)

| 协议 | IMEM 实体 | DMEM 初始模板 | PIE 1 / 2 / 3 / 4 实体字节 |
| --- | ---: | ---: | --- |
| LPDDR4 | 51,672 B | 220 B | 1,152 / 960 / 2,202 / 2,154 |
| LPDDR5 | 64,160 B | 1,334 B | 4,512 / 3,696 / 2,580 / 2,532 |

**频点。** 本例打印频率可用 `floor(4 × dram_clk / (1 + ((tpr2 >> (8 × P)) & 31)))` 复算。P1、P2、P3、P0 为 1200、800、400、1800 MHz。G 入口前 DMEM 字节偏移 `+6` 的小端半字依次为 2400、1600、1600、3600。F 对这个参数使用 1600 下限，不能把每个数都直接除二当作日志频率。[DMEM 差异](../dmem_deltas.csv)

**G 阶段是定位同系列接口的直接证据。** A733 用 `0x0a900000 + 2 × CSR 字地址` 做 16 位访问。[CSR 定义](../../references/ddr54.md#dwc-ddrphy-csr-all-cdefines) 中 `tAPBONLY=0xd0000`、[MicroReset 偏移](../../references/ddr54.md#dwc-ddrphy-csr-all-cdefines) 为 `0x99`，恰得 `0x0aaa0132`。ARM 先选 `0x0aaa0000=1`，再向复位寄存器写 `9 → 1 → 0`，对应复位并暂停、解除复位、开始执行。轮询 `0x0aaa0008`，从 `0x0aaa0064 / 0x0aaa0068` 合成 32 位消息，经 `0x0aaa0062` 应答后停机。与 [DWC G_execFW](../../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw) 的关键顺序相符。库要求成功码 7。固定组 2 首次模拟返回 `0xff` 时，返回 0 且未进入 DFI。

<a id="experiments"></a>

## 6. 两个方向的实验证据

### 6.1 板级参数怎样到达 PHY 和控制器

[全志 V881 的参数调试说明](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#dram配置参数详解) 把参数分成时钟、容量、驱动和端接、延迟、模式寄存器等。为了确认 A733 实际如何使用，本次每次只改组 2 的一个词，保持其余输入和模拟应答一致，比较 DDRC 写序列、PHY 非 SRAM 区写序列、每次进入 G 时的 DMEM 快照。下表偏移均相对 `buf`，DMEM 一律按字节计。

| 参数 | 输入变化 | 直接观察到的变化 |
| --- | --- | --- |
| `dram_dx_odt`，`+0x08` | 低字节 `0x0e → 0x0f` | C 的 PsLoop 在 `0x0a920090` 写 `0x0e00 → 0x0f00`，属于 PHY 配置。这个例子没有改变 DDRC 的 `ODTMAP` |
| `dram_dx_dri`，`+0x0c` | 低字节 `0x0f → 0x0e` | `0x0a920080` 写 `0x0f0f → 0x0e0e` |
| `dram_ca_dri`，`+0x10` | 低字节 `0x0f → 0x0e` | `0x0a960080` 写 `0x0f0f → 0x0e0e` |
| `dram_mr3`、`dram_mr11` | 分别 `6 → 7`、`0x1b → 0x1a` | 每轮 G 之前，DMEM `+0x62–65`、`+0x6a–6d` 各有 4 个字节随对应输入改变 |
| `dram_mr12`、`dram_mr14` | 分别 `0x44 → 0x45`、`0x1d → 0x1c` | 分别改变 DMEM `+0x6e–71`、`+0x76–7d`，覆盖每轮的 4、8 个字节 |
| `dram_tpr2`，`+0x60` | P1 编码 `5 → 11` | P1 日志 1200 → 600 MHz，DMEM `+6` 半字 2400 → 1600，CH0/F1 `DRAMSET1TMG0 @ 0x0a200000` 由 `0x20060a0d` 变为 `0x20030507` |
| `dram_tpr6`，`+0x68` | `0x3514 → 0x3515` | 在上述 LP5 观察范围内无差异。LP4 另有第 3 节的条件使用，不能推广成全库未用 |

[全部 233 条差分](parameter_effects.csv) 中 `PHY CSR word` 用半字地址偏移，`DMEM byte` 记录 G 前快照，不含 PMU 执行结果。不同协议的 CSR 同偏移可能含义不同，表中的电气编码未换算成欧姆值或 Vref 电压。MR 字节送入消息块能证明 ARM 准备了这些输入，无法直接给出颗粒端最后收到的命令序列。

### 6.2 PHY 的结果怎样反过来修改控制器

**本地参考软件与全志实现最值得比较的地方。** [DWC LPDDR 的 `dwc_ddrctl_cinit_apply_training`](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) 在这份资料中只有日志和成功返回，`post_phyinit` 第 286 行保留调用点。全志在同一阶段有具体算法。`mctl_channel_init+0x116` 调 PHY，成功后类型 9 在 `+0x126`、双通道时再在 `+0x132` 调 `mctl_com_set_channel_timing_after_phy`。该函数在 SD 的 `0x101c0`，980 字节完整匹配。类型 8 跳过这两个调用。

函数读取 PHY 的 DMEM 和 CSR，比较若干字节，等待 `OPCTRLCAM` 对应队列状态后用 `SWCTL/SWSTAT` 提交更新。仅在该函数读某个半字时，把模拟输入从 `0` 改为 `0x0404`，观察 CH0/F0 的变化。

| 相对 DMEM 的输入 | 受影响的控制器字段 | 计数变化 |
| --- | --- | --- |
| `+0x26` | `RANKTMG0.diff_rank_rd_gap` | 11 → 15 |
| `+0x28` | `RANKTMG1.rd2wr_dr`、`DRAMSET1TMG2.rd2wr`、`DRAMSET1TMG24.rd2wr_s` | 19 → 23、17 → 21、15 → 19 |
| `+0x2c` | `RANKTMG1.wr2rd_dr`、`DRAMSET1TMG2.wr2rd`、`DRAMSET1TMG9.wr2rd_s` | 34 → 38、18 → 22、13 → 17 |
| `+0x30` | `RANKTMG0.diff_rank_wr_gap`、`DFITMG1.dfi_t_wrdata_delay` | 9 → 13、7 → 11 |

最后一行本次又独立重跑。`0x0a100d04` 从 `0x0000090b` 变为 `0x00000d0b`，`0x0a100584` 从 `0x00070303` 变为 `0x000b0303`。这说明训练返回值会影响跨 Rank 间隔和 DFI 写延迟。若只看上电寄存器初值，就会遗漏这一步。[逐字段差分](../feedback.csv)

<a id="return"></a>

## 7. 到什么程度 Boot0 才认为成功

1. **DFI 握手。** 对照 [DWC 公共 DFI 序列](../../references/ddr54.md#dwc-ddrctl-cinit-common-sequences) 和 [LP5 MMIO](../lp5_mmio.csv) 的序号 178150 起。`mctl_dfi_init` 对 CH0 先写 `SWCTL=0`，`DFIMISC=0x11015 → 0x11035` 拉起 bit 5 的 `dfi_init_start`，`SWCTL=1` 提交。等 `SWSTAT[0]` 和 `DFISTAT[0]`，再打开窗口清启动位、清 `PWRCTL[11]` 退出软件自刷新。确认 `STAT[5:4]=0`、`STAT[1:0]=1`，随后清 `DFIMISC[0]`。收尾函数清 `RFSHCTL0[0]` 恢复自动刷新，将 `DFIMISC` 写为 `0x15014`。
2. **准备 DFS。** 多频点时 `dfs_cfg` 从 `0x0a021800` 起布置控制器操作、轮询、MR 和时钟切换命令，每 16 字节一个槽。LP5 组 2 生成 75 条，LP4 固定参数对照为 63 条，关 `tpr13[2]` 后为 0。这是预先生成的命令数。[DFS 记录](../dfs.csv)
3. **保存训练结果。** `tpr1[31]=0` 且 `tpr10[29]=1` 时执行。`save_phy_2d_training_result` 从 PHY 读取 72 个半字，取各自低 7 位后按四路打包成 18 个字，写到 `buf+0x80…+0xc7`。LP5 切换 MR16，按通道和 Rank 读 MR14、MR15，分别写 `buf+0xc8` 和 `buf+0xcc`，再写回 MR16。`tpr10[30]=0` 时清 bit 29，组 2 的 `0xb25f0000 → 0x925f0000`。单独清 bit 29 仍有 4 次 G，保存与启动固件是两个控制点。此处只证明 RAM 中的回写，未验证掉电后的持久化。
4. **算容量或读给定值。** 若 `para2[31]=1`，直接取 `[30:16]` 的 MiB 数。否则 `DRAMC_get_dram_size` 根据几何、Rank、通道等计算，写回 `para2` 高半字。组 2 的 `para1=0xa10a` 拆成低 4 位 10、`[11:4]` 为 16、`[13:12]` 为 2、`[15:14]` 为 2，另加 `para2[15:12]` 为 1。该分支得到 `2^(10+16+2+2+1−18)=8192` MiB，`para2` 从 `0x00001001` 变为 `0x20001001`。这是这组输入的推算值。仅置 `tpr13[16]` 的对照返回 6144 MiB，指定 `para2=0x90001001` 则返回 4096 MiB。
5. **短读写测试。** `dramc_simple_wr_test` 向两个窗口各写读 4096 个 32 位字，模式为 `0x01234567+i` 和 `0xfedcba98+i`。第一处 `0x40000000`，第二处偏移为 `floor(min(容量MiB,4096)/2)` MiB。8192 样本的第二处为 `0xc0000000`。每个窗口只测 16 KiB。
6. **交还 Boot0。** 关键步骤失败或短测报错，`init_DRAM` 返回 0。[公开 main 的错误分支](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L79) 清理后跳 FEL。成功时先得到库返回的 MiB，`BT0_head.dram_size` 非零还会覆盖该值，SD 指令也读头部 `+0x318`。这层覆盖发生在库内短测之后。之后 `mmu_enable(dram_size)`、初始化堆。公开 Boot0 在满足下一阶段头部存在且未走 RTOS 等条件时，[写入容量并复制 32 个词](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L161)，另有受 `CFG_SUNXI_BOOT_PARAM` 控制的参数区传递。本文到此为止。

<a id="v881"></a>

## 8. 怎样使用全志 V881 文档

| 全志原厂章节 | 放到 A733 这条调用链里怎么读 |
| --- | --- |
| [DRAM 基础知识 · DDR IP](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-basics/#ddr-ip) | 用于区分控制器的命令和时序、PHY 的引脚和采样、两者之间的 DFI。对应第 4、5、7 节 |
| [DRAM 参数调试 · 读写训练](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#读写训练原理) | CK 与 CA/CS、写 DQS 与 DQ、读 DQS 与 DQ 的采样关系，以及端接、驱动和 Vref，解释了为何要做训练。A733 可观察到主机设参、启动固件和消费结果。PMU 内部是否扫某一项、选点次序和算法尚不能确定 |
| [DRAM 参数调试 · 参数定义](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#dram_type) | 类型 8/9 和手动容量位与 A733 样本相符。V881 的 `para1` 低位按页大小、`[15:12]` 按 Bank 解释，A733 库的容量运算见第 7 节。V881 的 `dram_zq / dram_odt_en` 与 A733 的 `dx_odt / dx_dri / ca_dri` 不能直接互填。全志也说明 [tpr13 随项目定义](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#dram_tpr13) |
| [DRAM 新物料适配流程](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-new-bringup/) | DragonHD 低频试配、调驱动和端接、提频、验证后同步到 FEX 属于物料导入。启动时用已选参数执行初始化。上电短测并不覆盖高带宽压力、冷热环境、反复重启和自刷新验证 |
| [DRAM 基础参数](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/basic-ddr-param/) | 该页列 V881 的 SiP DDR2/DDR3 和外挂 DDR3 例子。分析 A733 LPDDR4/5 时以对应板卡 FEX 和库的读写为准 |

<a id="verify"></a>

## 9. 复核入口

先按[复现指南](../../docs/archive/08-replay.md)准备工具，在 `DDR/` 运行以下命令。寄存器名取自[历史注释](../../references/observed.csv)，脚本重新计算地址、次数、写值和调用者。

```powershell
python -B docs/tools/fetch.py history
python -B docs/tools/check.py --history
$bsp = '.inputs/bsp/u-boot-aw2501'
$board = "$bsp/spl-pub/board/a733/libsun60iw2p1_sdcard.a"
$lib = "$bsp/dramlib/sun60iw2p1/spl_libdram/libdram"
arm-none-eabi-objdump -dr -j .text.init_DRAM $board
arm-none-eabi-objdump -dr -j .text.init_DRAM -j .text.mctl_channel_init $lib
```

[verify_bsp.py](verify_bsp.py) 复用 [verify.py](../verify.py) 的匹配函数和 [trace.py](../trace.py) 的主机模型，仅运行 BSP 核验。它重建本目录的 TXT 和三个 CSV，校验普通 SD 的入口、板级符号大小、选参与缓存分支、LP5 基准 MMIO 是否与现有记录逐行一致、参数差分、一个反馈案例和一次 PMU 失败。同时重跑 LP4 的 Rank 回退与固定参数、LP5 的单频及关闭保存对照。其余容量例子引用已有 [回放表](../cases.csv) 中的 V0.601 行。脚本没有调用打包工具，不会读写实际启动介质。

**实板复核优先级**　先记下 Boot0 哈希、选组日志、最终 `buf` 的类型和时钟以及 `tpr13`。随后在各次 G 返回、下一个 F 装入前保存 DMEM，并在 `mctl_com_set_channel_timing_after_phy` 前后读 `RANKTMG0/1`、`DRAMSET1TMG2` 和 `DFITMG1`。这样可以区分选参差异、训练失败和训练后时序回填差异。
