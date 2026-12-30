[入口](README.md) · [工作区与历史](01-context.md) · [下一章 init_DRAM](03-init.md)

# 02 Boot0 用了哪个库，buf 从哪里来

**先辨认产品的构建目标，接着确认最终镜像中的调用，再去看选参。** 三者分别决定代码来源、实际执行的初始化实现和这次启动用的输入。

## 1. 同一段入口的两条编译路径

[公开 nboot 入口](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73) 先调用 `sunxi_bootparam_load()`，随后按编译期宏分支取参数。可将相关源码简化为

```c
sunxi_bootparam_load();
#ifdef FPGA_PLATFORM
    dram_size = sunxi_fpga_dram_init(sunxi_bootparam_get_dram_buf());
#else
    dram_size = init_DRAM(0, sunxi_bootparam_get_dram_buf());
#endif
```

公开 main 没有先根据加载函数的返回值决定是否取指针。下面三条路径各有直接证据。

| 路径 | 观察结果 | 复核入口 |
| --- | --- | --- |
| 公开 `spl-pub`，`b=a733` | `common.mk` 启用 FPGA，芯片头文件还直接定义同名宏。配置命令会生成忽略提交的文件，缺少生成物不能证明从未配置过 | [common.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L44) · [sun60iw2p1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/configs/sun60iw2p1.h#L11) |
| 仅关掉 FPGA 宏，仍取公开板级库 | MMC 取 `libsun60iw2p1_sdcard.a`，实为可重定位 ELF。其 `init_DRAM` 只有 18 字节，调系统和通道初始化后正常返回 0。SD、NAND、FES、SBOOT 均见此实现 | [nboot 链接规则](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/Makefile#L62) · [反汇编](../analysis/bsp_boot0/entry_evidence.txt) |
| Radxa A7A、A7Z 常规 SD 目标 | 复制含完整 DRAM 逻辑的普通 Boot0 模板，用板级参数更新副本。SD 中实际调用与 V0.601 的 308 字节入口匹配 | [Makefile.local](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79) · [打包追踪](../analysis/bsp_boot0/README.md#entry) |

公开板级库中，Bootparam 弱加载函数直接返回 0，弱取址实现返回 `BT0_head+0x38`。强符号可以覆盖它们。FPGA 入口先试 bitfile 初始化。`0x03000024[14]` 置位走 Xilinx MIG 路径，返回 2048 MiB。另一条 r3p5 路径回退到 `mctl_init`，内部固定参数、软训练，返回 1024 MiB。详细寄存器和读写测试见 [FPGA 分析](../analysis/bsp_boot0/README.md#entry)。

### 为什么不能靠换一个库文件重建普通 Boot0

常规打包的数据流如下。`boot_package.fex` 与 Boot0 独立生成。`boot0_sdcard.fex` 这类名称还可能指二进制，请先辨认文件类型。

```text
板级 sys_config.fex → script → sys_config.bin ───────────────┐
device-a733/bin/boot0_sdcard_sun60iw2p1.bin → 复制到输出目录 ─┴→ update_boot0 → update_chip
                                                                    ↓
                                                   out/radxa-cubie-a7a/boot0_sdcard.bin
```

改动 `boot0_main.c`、替换 `spl_libdram/libdram` 不会自动改变这条流程中模板的可执行部分。另列的 [源码构建目标](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L164) 才进入 `spl-pub`。传给 ARISC 的 `LICHEE_DRAMLIB_PATH` 属于 `scp.bin` 构建。

此前临时链接实验（仅保留结论，未纳入自动回归） 发现直接加入 V0.601 会冲突 `init_DRAM` 和 `mctl_sys_init`。仅在临时副本消除重定义后，仍缺 `set_ddr_voltage_ext` 和 `sunxi_smc_en_with_glitch_workaround`，且超出 [公开链接布局](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/arch/arm/cpu/armv7/boot0.lds#L35)。该布局从 `0x44000` 到 `0x54000`，失败 map 的 `_end=0x7d28c` 含 BSS。64 KiB 是该布局限制，不能据此给芯片 SRAM 容量下结论。普通 SD 的两个调用目标分别落在文件 `0x165dc` 和 `0x1fa8`，后者仅 `bx lr`。A527 板级库内有与其独立库匹配的 340 字节实现，可参考集成思路，库不能跨 SoC 直接替换。

## 2. 镜像中的实证

下面全部是**未更新普通模板的文件偏移**，带 `_lpddr5` 后缀的镜像没有纳入统计。函数按 ELF 已知重定位屏蔽后匹配，短函数、多处匹配和缺失函数不算唯一命中。再独立解码能定位调用双方的直接分支，对比目标，验证 LP4/LP5 的 IMEM、DMEM 和各四组 PIE 数组。

| 介质 | 调用位置 → init_DRAM | 唯一匹配 / 52 | 分支一致 | 数组完整匹配 |
| --- | --- | ---: | ---: | ---: |
| SD | `0x170c6 → 0x2bdc` | 46 | 214 | 12 |
| NAND | `0x15728 → 0x2c34` | 46 | 214 | 12 |
| SPI NOR | `0x15ca0 → 0x2bbc` | 46 | 214 | 12 |
| UFS | `0x16f86 → 0x2bf0` | 45 | 206 | 12 |

[模板和哈希](../analysis/inputs.csv) · [唯一命中](../analysis/aw601_match.csv) · [调用核验](../analysis/aw601_branches.csv) · [符号引用](../analysis/aw601_refs.csv)

普通 SD 执行 `0x170ba → 0x2ab4` 加载，`0x170be → 0x2aa8` 取指针。随后把指针传给 `r1`、清 `r0` 并调用 `0x2bdc`。加载和取指针两个内部函数的名称按调用点与行为归纳。独立 ELF 提供 `init_DRAM` 符号。不能从这些结果推断已恢复厂商完整源码或原始链接命令。

## 3. 三份不同的参数

| 时刻 | 所在位置 | 最容易误判的地方 |
| --- | --- | --- |
| 打包前后 | [FEX](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L108) → `sys_config.bin` → Boot0 头 | 原 SD 模板头 `+0x38` 的 128 字节全零。包内不同文件可以保留不同数目的候选组 |
| 板级选组后 | 运行中的主组 `0x47038` | `[dram_para2]` 是组名，`dram_para2` 是组内一个词 |
| 调库前 | SD 的 `buf=0x830a8` | 通过校验的旧 Bootparam 可以替代刚选中的参数，最终看 `r1` 指向的内容 |

头部定义见 [private_boot0.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46)、[boot0_head.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_head.c#L56)、[boot_param.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L17)。下列选组到缓存的完整算法来自普通 SD 指令和回放。公开 nboot 可以解释入口与布局，未找到这组普通镜像函数的完整 C 实现。

### A7A 模式 3

SD 文件 `0x42e8` 的选组函数检查头部 `+0x94` 的最高位、`dram1.0` 和 `DRAM.ext` 等。A7A 表中配置 `gpadc_channel=1`、PH16、PH17。该版模式 3 使用八个 ADC 参考点的相邻中点确定档号，首个有效 GPIO 提供高位。有效扩展组首字非零才复制。FEX 注释中更多 GPIO 和组数的描述不能替代这版指令。

```text
group = adc_bin_0_to_7 + 8 * first_valid_gpio_level
if group > 0 and candidate_exists_and_nonzero:
    header[0x38 : 0xb8] = 128 bytes from header + 0x374 + (group - 1) * 0x80
read 4 blocks of 512 bytes at runtime into 0x82ca8
if magic, boot0_checksum, checksum, chip_id all pass:
    retain cached ddr_info
else:
    clear 2048 bytes, copy 128 bytes from current header group to ddr_info
    set metadata and update request
return 0x82ca8 + 0x400
```

`ddr_info` 提供 **512 字节**，前 32 个小端 32 位词为基本参数。保存训练结果还会写到 `+0x80…+0xcf`。实际接入应保留定义的扩展区和有效上下文。仅为 32 个词分配内存会产生越界访问。

[九组模拟](../analysis/bsp_boot0/parameter_source.csv) 中 ADC=608、GPIO0=0 时头部组 2，GPIO0=1 时组 10，切换 GPIO1 未改变结果。ADC=1315 选到空组回退到主组。头部为组 2 且有效缓存含组 1 时实际输入是组 1。分别破坏 Boot0 校验值、芯片 ID 和校验和则回组 2。输入为人工实验值，未测实物 ADC 或 GPIO。

### 后续 U-Boot 的写回

在 [Radxa U-Boot 的 sunxi_boot_param.c](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c) 中，`sunxi_bootparam_down` 调用 `sunxi_bootparam_format` 检查 magic 和更新标志。未定义 `ALWAYS_DRAM_TRAINING` 时，格式化路径会设置 `pdram[23]` 的最高位，随后清更新请求。通过检查后交给 `sunxi_flash_download_boot_param`。具体板卡是否持久化成功，还需留存介质内容和对应构建的实测证据。

[第 14 章](14-bootparam.md)沿这条路径继续追踪 80 字节扩展区。A7A 模拟中写入失败时，外层函数仍返回 0。核实持久化需要比较介质读回和下一次启动的输入。

## 4. 故障定位顺序

改表仍显示旧值时，依次留存正式启动介质、打包命令与产物哈希、头部主组和扩展组、选组日志、Bootparam 校验状态、`init_DRAM` 入口的 32 词和扩展区。别先清空启动介质或改多个电气参数。若仅容量不符，再同时检查 `para2[31]`、`tpr13` 和 Boot0 头 `+0x318` 的后置覆盖。
