# 02　Radxa 的 Boot0 是怎样调用到 libdram 的？

[English](../02-boot0.md) · [中文目录](README.md)

打开 [nboot/main/boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73-L85)，有一段看起来很明确的代码。

```c
sunxi_bootparam_load();
#ifdef FPGA_PLATFORM
    dram_size = sunxi_fpga_dram_init((void *)sunxi_bootparam_get_dram_buf());
#else
    dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
#endif
```

但往下翻 A733 的板级文件，马上会遇到两个疑问。明明是已经量产的板子，为什么公开配置里还定义着 `FPGA_PLATFORM`？就算把这个宏关掉，找到的 `init_DRAM` 怎么只有十几字节，最后还会返回 0？

这两处代码都没看错。问题出在我们默认了一个前提，认为手里的这份 Boot0 一定是由旁边的 `spl-pub` 目录现场编译出来的。**Radxa 的 AW2501 常规 A7A SD 打包直接使用全志预编译的 Boot0。** 这样一来，源码里选中了哪个分支，和已经打包的固件实际执行哪个函数，就需要分别确认。

## 从最后装到卡上的文件倒着找

我先看的是 [Radxa 的安装脚本](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/setup/u-boot_setup-allwinner-a733.sh#L21-L28)。它分别取出 `boot0_sdcard.bin`、`boot0_ufs.bin` 和 `boot_package.fex`，各自有自己的写入位置。以这份脚本中的 512 字节扇区为单位，SD Boot0 从第 256 个扇区开始，换算成镜像内的字节位置就是 `0x20000`。后面的 `boot_package.fex` 从第 24576 个扇区开始。这个区别很有用，重新生成包含 U-Boot 的固件包，前面的 Boot0 代码完全可能没变。

然后从[顶层 Makefile](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/Makefile#L5)的 `all`、[Makefile.extra 的 build](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/Makefile.extra#L29)、[产品列表](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L14)追到 [radxa-cubie-a7a 目标](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L275-L284)。这里要关注的是目标依赖的完整路径。省掉中间的变量后，实际会遇到三个很像的名字。

| 文件 | 它是怎样来的 |
| --- | --- |
| `device-a733/bin/boot0_sdcard_sun60iw2p1.bin` | 仓库中已有的全志预编译模板 |
| `spl-pub/nboot/boot0_sdcard_sun60iw2p1.bin` | 从公开的 nboot 代码单独构建得到的产物 |
| `out/radxa-cubie-a7a/boot0_sdcard.bin` | A7A 产品目标要求生成的那个文件，安装脚本最终取用它 |

那第三个文件是从前面哪一个来的？[生成规则](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107)写得很具体。下方摘出决定输入来源的三行。

```makefile
out/radxa-cubie-a7a/boot0_sdcard.bin: device-a733/configs/cubie_a7a/sys_config.bin
	cp device-a733/bin/boot0_sdcard_sun60iw2p1.bin $@
	tools/pack/pctools/linux/mod_update/update_boot0 $@ $< SDMMC_CARD
```

`$@` 是刚生成的 `out/…/boot0_sdcard.bin`，`$<` 是第一个依赖 `sys_config.bin`。继续追这个依赖，[上面的 script 规则](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79-L86)会把 [A7A 的 sys_config.fex](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex) 转换为二进制参数。`cp` 先把已有 Boot0 复制到输出目录，`update_boot0` 再把板级参数写到这个副本中，后面还有 `update_chip`。这就把初始化程序和板级参数两个不同来源合到了一起。

为什么还能搜到 `make -C spl-pub`？因为 [第 164 行](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L164-L170)确实另写了编译 nboot 的目标，只是它生成的是表中的第二个文件。还有一处 [LICHEE_DRAMLIB_PATH](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L178-L188) 也很像我们在找的链接命令，跟进去却是 ARISC 的构建，产物是 `scp.bin`。它并不能解释 ARM 侧 Boot0 是怎么接入 `spl_libdram/libdram` 的。Radxa 在 [2018.07-3 的变更记录](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/debian/changelog#L122-L128)中也专门记了一笔改用全志预编译 Boot0。

所以在这条构建路径上，如果给 `boot0_main.c` 加一条打印，重新打包时这句打印并不会自动进到 SD Boot0 里。如果改的是 `sys_config.fex` 中某组参数，打包工具确实能接触到它。至于启动时最后会不会用这一组，还要往下看。

还有一份很直观的旁证。对 [R6 的 CLI 和 KDE 发行镜像](https://github.com/radxa-build/radxa-a733/releases/tag/rsdk-r6)，在 `0x20000` 处按 `eGON.BT0` 头给出的长度各取出 245760 字节。两个启动块相同。与普通 SD 模板比较，只有头部 399 个字节不同，后面执行初始化的代码相同。仅比较整个文件的哈希，会因为头部已经写进板级参数而得出“文件不同”，却看不出具体改了什么。到 R9，启动块和里面的 DDR 实现都换了，版本差异在[电源篇](09-power.md#evidence)另有对照。

## nboot 源码能解释启动的哪一段？

芯片刚开始执行 Boot0 时，外部 DRAM 还不能作为普通内存使用。Boot0 先在片内完成板级初始化，再把一块已经准备好的参数区交给初始化函数。下面保留了 [boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L48-L113) 里和 DRAM 有关的调用顺序，省去了按键、串口和调试分支。

```c
if (sunxi_board_init())
    goto _BOOT_ERROR;

sunxi_bootparam_load();
void *buf = (void *)sunxi_bootparam_get_dram_buf();
#ifdef FPGA_PLATFORM
dram_size = sunxi_fpga_dram_init(buf);
#else
dram_size = init_DRAM(0, buf);
#endif
if (dram_size == 0)
    goto _BOOT_ERROR;
if (BT0_head.dram_size > 0)
    dram_size = BT0_head.dram_size;

mmu_enable(dram_size);
malloc_init(CONFIG_HEAP_BASE, CONFIG_HEAP_SIZE);
if (sunxi_board_late_init() || load_package())
    goto _BOOT_ERROR;
/* 接下来才从固件包取出 U-Boot 等镜像 */
```

这里有两个容易忽略的细节。第一，`init_DRAM` 拿到的是内存指针，进入它时已经选好了参数。第二，返回值以 MiB 为单位。即使头部写了指定容量，也要先通过返回值非零的判断。一个固定返回 0 的实现走不到加载 U-Boot 那一步。

## 为什么公开目录里的同名函数对不上？

这里得分开看预处理和链接。预处理器决定保留哪一句调用，链接器再去找这一句调用的函数体。A733 的 [common.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L44) 设置了 `CFG_FPGA_PLATFORM=y`，[sun60iw2p1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/configs/sun60iw2p1.h#L11) 还直接定义了 `FPGA_PLATFORM`。两处都要看。源码树里没留下生成后的配置文件，只能说明看不到上一次配置的产物，不能据此断定厂商没有配置过。

[dram_v1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/arch/dram_v1.h#L67) 只给出了 `init_DRAM` 的声明。MMC 目标选入哪个对象，要看 [nboot/Makefile](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/Makefile#L61-L68) 的这一行。

```makefile
A-LIBS-$(CFG_SUNXI_SDMMC) := $(TOPDIR)/board/$(CP_BOARD)/lib$(PLATFORM)_sdcard.a
```

把板名和平台名代进去，就是 [board/a733/libsun60iw2p1_sdcard.a](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/libsun60iw2p1_sdcard.a)。它虽然后缀是 `.a`，文件头显示的却是一个 ARM 可重定位 ELF。用 `readelf -Ws` 可以直接看它导出的符号。[符号记录](../../analysis/bsp_boot0/entry_evidence.txt)里有两个名字都像入口的函数，`sunxi_fpga_dram_init` 占 24 字节，`init_DRAM` 占 18 字节。

此前用同一份 `boot0_main.c` 做过两次临时编译和链接。保留公开配置时，`main` 调用 `sunxi_fpga_dram_init`。同时取消两个 FPGA 定义后，调用确实换成了 `init_DRAM`。这一步证明宏起效了。接下来把第二次链接出来的函数完整展开，才能看到另一个问题。下列地址只属于那次临时链接。

```asm
00045fb4 <init_DRAM>:
45fb4: push  {r3, lr}
45fb6: mov   r0, r1
45fb8: bl    45f64 <mctl_sys_init>
45fbc: movs  r0, #0
45fbe: bl    45e44 <chan_init>
45fc2: movs  r0, #0
45fc4: pop   {r3, pc}
```

这两条 `movs r0, #0` 很容易读混。第一条在调用前，把 0 放到第一个实参的位置，所以是 `chan_init(0)`。第二条已经在 `chan_init` 返回之后了，接下来直接出栈返回。因此无论子函数刚才给了什么结果，这里都会向调用者返回 0。

```c
int init_DRAM(int type, void *buf)
{
    mctl_sys_init(buf);
    chan_init(0);
    return 0;
}
```

所以它并非完全没有操作硬件。真正的问题是，即使前面两步都走完，`main` 仍然会打印 `init dram fail`，进入 `_BOOT_ERROR`。前面提到的头部容量覆盖根本没有机会执行。改 FEX 里的容量或频率同样改变不了最后那条清零指令。

### 会不会只是少链接了一份库？

同一套源码里有一个很好的对照物。[A527 的 MMC 板级库](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a527/libsun55iw3p1_sdcard.a)和[它自己的独立 libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun55iw3p1/spl_libdram/libdram)中，`init_DRAM` 都有 340 字节。更有说服力的是，两边 22 处重定位的位置、类型和引用目标都一样，去掉这些位置后余下字节也相同。实际临时链接的 `main` 就跳进了这 340 字节的实现。板级对象里已经带着 DDR 代码，链接命令自然可以不再单列一个 `libdram`。

A733 的情况不同。公开的 SD、NAND、FES、SBOOT 板级对象里看到的都是上述 18 字节入口，[独立的 V0.601](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram) 入口却有 308 字节。此前把两者直接放到同一次临时链接里，首先报的是 `init_DRAM` 和 `mctl_sys_init` 重复定义。只在实验副本上把两个板级符号改成弱定义，再由独立库接管，才看到了后面的三个缺口。

| 临时链接暴露的问题 | 回到成品 Boot0 可以看到什么 |
| --- | --- |
| 缺少 `set_ddr_voltage_ext` | 普通 SD 中 `dram_vol_set` 的 11 处静态调用都指向 `0x165dc`。在 PRO3 的一次 LPDDR5 启动中只走其中三处 |
| 缺少 `sunxi_smc_en_with_glitch_workaround` | `mctl_sys_init + 0x5a` 调到 `0x1fa8`。这份镜像在该地址只有 `bx lr`，直接返回。接口名称本身不能说明它做了哪些操作 |
| `boot0 image has exceeded its limit` | [公开配置](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L9-L10)从 `0x44000` 开始，给了 `0x10000` 字节。[链接脚本](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/arch/arm/cpu/armv7/boot0.lds#L35)检查的上限是 `0x54000`，实验 map 中含 BSS 的 `_end` 已到 `0x7d28c` |

最后一行说明当前链接布局放不下这种组合。64 KiB 是这份构建配置的限制，不能用来推断 A733 物理 SRAM 的总量。反过来，成品里有完整代码，也不等于公开目录已经提供了当时生成成品用的全部构建条件。

## 参数指针最终指向哪一组？

[Boot0 头](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46)有一组基础参数和 15 组扩展参数，每组 32 个字。另有一块 2048 字节的 [Bootparam](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L28-L44)，里面的 `ddr_info` 占 512 字节。[boot0_head.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_head.c#L56-L90) 把基础区置零并写入 `DRAM.ext` 标记。这里定义的是打包前的初始布局，运行时怎么选组在这个文件里看不到。公开板级库的弱实现也只返回基础表地址。以下选组、校验和复制行为来自[普通 SD 模板](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)的指令和[选组回放](../../analysis/bsp_boot0/parameter_source.csv)。

先把几个数组分清楚。根据 [private_boot0.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46-L92)、[spare_head.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/spare_head.h#L141-L155) 和 [boot_param.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L28-L44)，在对应配置下用 `offsetof`、`sizeof` 核对布局，可以算出下面几个位置。

| 以哪里为起点 | 里面的内容 | 相对位置 |
| --- | --- | --- |
| `BT0_head` | 默认的 32 个参数，后续可能被选中组替换 | `+0x38` |
| `BT0_head` | 扩展头版本、`DRAM.ext` 标记、模式、ADC 通道、GPIO 配置 | `+0x340、+0x348、+0x350、+0x351、+0x354` |
| `BT0_head` | 扩展参数数组，第 1 组位于数组下标 0 | `+0x374`，以后每组间隔 `0x80` |
| `Bootparam` | 独立的 DDR 参数区，开头同样是 32 个基本参数 | `+0x400`，整个 DDR 区占 `0x200` |

扩展头里还有一处条件编译。`CFG_DRAM_SELECT_VERSION_2_0` 成立时，声明的是 `dram_para[32][32]`。这里核对的 A733 配置使用另一支 `dram_para[15][32]`，再加上前面的基础组一共 16 组。这解释了为什么看某些 FEX 注释会以为有 33 组，按当前模板去读却对不上。

### 第一次选择发生在什么地方？

[A7A 的选组配置](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L100-L115)指定 `select_mode=3`、`gpadc_channel=1`，并列出了 PH16 和 PH17。这里还没开始和 DDR 通信。板上识别电阻的分压先提供一个装料线索，Boot0 据此找到一套起始配置。此处的 608 mV 是 ADC 的输入，跟颗粒 VDDQ 的工作电压无关。

公开的 `boot0_main.c` 在这个位置只写了一句 `sunxi_board_init()`。实际模板在 `0x17058` 跳到 `0x1fac`，里面的 `0x2008` 再跳到 `0x42e8`。模式 3 分支先把 ADC 输入与相邻两个参考值的中点比较，得到一个档号。随后查找有效 GPIO 配置，找到第一项就转去读取电平。最后那条 `adds.w r4, r7, r4, lsl #3` 把 GPIO 电平左移三位后加到 ADC 档号上。

FEX 注释中提到两个 IO，头文件却写一个 IO 加 GPADC。到底听哪一个？我们把 ADC 固定为 608，只改变两个模拟引脚。这四行直接来自[选参实验](../../analysis/bsp_boot0/parameter_source.csv#L2-L5)。

| PH16 | PH17 | 头部最后选中的组 | 空缓存时收到的参数 |
| ---: | ---: | ---: | --- |
| 0 | 0 | 2 | 1800 MHz，类型 9 |
| 0 | 1 | 2 | 1800 MHz，类型 9 |
| 1 | 0 | 10 | 1800 MHz，类型 8 |
| 1 | 1 | 10 | 1800 MHz，类型 8 |

保持 PH16 不变，翻转 PH17 没有影响。保持 ADC 不变，翻转 PH16，组号恰好相差 8。结合指令就能解释，这份模板在当前 GPIO 列表里找到了有效的 PH16，已经无须继续取 PH17。这里的结论限于这条模式 3 路径，并不能推断所有版本都忽略第二个 GPIO。

再对照 [A7A V1.10 原理图第 6 页](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=6)和 FEX 注释，PH16 为低时，163、382、608、811 mV 对应第 0、1、2、3 组，分别为 CXMT 的 4、6、8、12 GB 配置。1800 mV 对应第 7 组。PH16 为高且分压为 608 mV 时则选到了为 A7Z 准备的第 10 组。因此同一份表中出现另一套协议参数，和 A7A 本身使用 LPDDR5 并不矛盾。

### 已经选好第 2 组，为什么进库的却能是第 1 组？

到这一步，代码只做完了第一次选择。以第 2 组为例，它在 `BT0_head + 0x374 + (2 - 1) × 0x80`，也就是 `+0x3f4`。程序把这里的 128 字节复制到 `BT0_head + 0x38`。如果只是在板级初始化返回时检查这个位置，看到第 2 组完全正确。接下来 `0x170ba` 处的调用加载独立 Bootparam，`0x170be` 处的调用取出最终指针。简化后相当于

```c
unsigned group = adc_bin(adc) + 8 * first_valid_gpio_level();
if (group > 0 && group < 16)
    memcpy(head.base, head.extra[group - 1], 128);

if (!load_and_validate_bootparam(&bp)) {
    memcpy(bp.ddr_info, head.base, 128);
    request_bootparam_update(&bp);
}
unsigned mib = init_DRAM(0, bp.ddr_info);
```

这里容易混淆两个基址。此镜像的头部基础表位于 `0x47000 + 0x38 = 0x47038`，独立参数块里的 DDR 区则位于 `0x82ca8 + 0x400 = 0x830a8`。传给 `init_DRAM` 的是后一个地址。两次启动即便指针一样，里面的数据也可以来自不同的组。

再展开 `0x2ab4`。它先取得存储布局给出的基准扇区，减去 8，连续读取四个 512 字节块。校验时先看 `bootpara` 标记，接着把 Bootparam 中的 `boot0_checksum` 与当前 Boot0 头中 `+0x0c` 的校验值比较，再检查整块参数的校验和，最后核对四个芯片标识字。下面用结构化的名字还原其中一部分，省略存储初始化和打印。

```c
for (unsigned i = 0; i < 4; ++i)
    read_sector(base_sector - 8 + i, (uint8_t *)bp + 512 * i);

bool valid = magic_ok(bp) &&
             bp->header.boot0_checksum == current_boot0_checksum &&
             checksum_ok(bp, 2048) &&
             same_chip_id((uint8_t *)bp + 0x600);

if (!valid) {
    memset(bp, 0, 2048);
    memcpy(bp->ddr_info, head_base_para, 128);
    bp->header.transfer_flag |= 1;
    memcpy(bp->header.magic, "bootpara", 8);
    bp->header.boot0_checksum = current_boot0_checksum;
    copy_chip_id((uint8_t *)bp + 0x600);
}
```

注意 `if` 后面没有一个“校验通过也复制当前组选项”的分支。选择第 2 组的代码只影响了 Boot0 头，`init_DRAM` 最后取的却是另一块内存。这就是为什么只看串口的 `select dram para2` 仍然不能确定输入。

[后四组对照](../../analysis/bsp_boot0/parameter_source.csv#L7-L10)刻意让两份数据不同。ADC 和 GPIO 始终选第 2 组，存储区事先放入第 1 组。校验通过时，`0x47038` 里仍是第 2 组，`0x830a8` 却是第 1 组，进入库的时钟也从 1800 变成了 2400。只改 Boot0 校验标识、只改芯片标识、只破坏参数块校验和，三次都退回了第 2 组。这样可以区分“重新选了一次组”和“最后采用了另一份已存参数”。

这也给“明明改了 FEX，板子是不是还在用上一次的值”加了一个很重要的前提。实验里故意让旧组数据带着能通过当前校验的标识。真正重新打包后，如果 Boot0 头的校验值已经改变，原来存下的 `boot0_checksum` 就会对不上，旧块会被拒绝。只有在标识和整块校验都通过的情况下，才可能出现上面那种覆盖。因此不能单凭卡上留有旧数据就断定它一定优先生效。

这个实验由 [verify_bsp.py](../../analysis/bsp_boot0/verify_bsp.py#L156-L245) 提供 ADC、GPIO、扇区数据和芯片标识，再从镜像里分别执行 `0x42e8`、`0x2ab4`、`0x2aa8`。组号和是否回退由 ARM 指令算出。这里为了分离出选组行为，实验给了模拟基准扇区。实际 A7A 的默认扇区起点在[两次启动实验](07-training.md#reuse)里另行验证。

顺带一提，公开板级库中确实有带名字的 `sunxi_dram_handle`，也能看到它处理 `DRAM.ext` 和复制 128 字节。但该对象中的 `sunxi_board_init` 没调用它，前面的两次临时链接也都没保留它。`sunxi_bootparam_load` 是直接返回 0 的弱实现，`sunxi_bootparam_get_dram_buf` 的弱实现返回 `BT0_head + 0x38`。如果照着这个弱实现理解预编译固件，就会把上面整个缓存分支漏掉。

## 最后怎样确认执行的是那句 init_DRAM(0, buf)？

从[普通 SD 调用现场](../../analysis/bsp_boot0/entry_evidence.txt#L16-L26)连续看七条指令，正好能把前面的几个问题接到一起。

```asm
170ba: bl    0x2ab4
170be: bl    0x2aa8
170c2: mov   r1, r0
170c4: movs  r0, #0
170c6: bl    0x2bdc
170ca: mov   r5, r0
170cc: cbnz  r0, 0x170d2
```

最后在文件偏移 `0x170c2`，返回的指针被放进 `r1`，`r0` 清零，`0x170c6` 的 `bl` 跳到 `0x2bdc`。这个目的地址与 [V0.601 的 308 字节入口](../../analysis/aw601_match.csv)唯一匹配。到这里，源码里的 `init_DRAM(0, buf)` 就和预编译固件里的实际调用接上了。

还可以把这条调用放回完整的 SD 镜像里看。假如打开的是上面提到的 R6 解压镜像，前面还隔着 `0x20000` 字节。假如用调试器观察，Boot0 已经加载到 `0x47000`。同一处调用和同一处入口就会各有三个数字。

| 看哪一处 | Boot0 文件内 | R6 整盘镜像内 | 加载后实际指令地址 |
| --- | --- | --- | --- |
| `bl init_DRAM` 这条调用 | `0x170c6` | `0x370c6` | `0x5e0c6` |
| `init_DRAM` 的第一条指令 | `0x2bdc` | `0x22bdc` | `0x49bdc` |

在调用处看 `r1` 可以知道本次真正使用哪块内存，在返回后的 `0x170ca` 看 `r0` 才能知道库给了多少 MiB。`mov r5, r0` 先把容量留住，`cbnz` 检查的还是原来的值。这两个观察点之间，[下一篇](03-init.md)的整个控制器配置、训练、容量计算和读写自检都已经发生了。

再往后看，[update_uboot_info](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L148-L169) 会把容量和前 32 个字复制到 U-Boot 头中，启用 Bootparam 支持时还会传递完整块。公开源码的失败路径则在 [`_BOOT_ERROR`](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L140-L147) 清理环境并跳转到 FEL。到这里就能理解 Boot0 为什么在这么早的阶段关心返回容量，后面的地址空间、固件包加载和向 U-Boot 交付内存信息都依赖这一步成功。

[怎样在裸镜像中找到这个函数](01-context.md) · [进入 init_DRAM](03-init.md) · [目录](README.md)
