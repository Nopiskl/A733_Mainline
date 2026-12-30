# 02　Radxa 的 Boot0 是怎样调用到 libdram 的？

Cubie A7A 常规 SD 包采用全志预编译的 Boot0。Radxa 在打包时把板子的 DDR 参数填进这份固件，执行初始化的 ARM 代码和 PHY 训练程序已经在固件里了。这也解释了一个看似矛盾的现象。公开的 `spl-pub` 里能找到一个始终返回 0 的 `init_DRAM`，而用同一套仓库打出来的 A7A 镜像却可以正常启动。

## 打包时用了哪一个文件？

[Makefile.local 的 A7A 目标](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L275-L285)依赖 `out/radxa-cubie-a7a/boot0_sdcard.bin`。[这个文件的生成规则](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107)很短，最关键的两行是

```makefile
cp device-a733/bin/boot0_sdcard_sun60iw2p1.bin $@
tools/pack/pctools/linux/mod_update/update_boot0 $@ $< SDMMC_CARD
```

这里的 `$@` 是刚复制出来的 Boot0，`$<` 是从 [cubie_a7a/sys_config.fex](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex) 转换来的 `sys_config.bin`。随后 `update_chip` 继续处理这份输出。修改 FEX 能改变 Boot0 拿到的数据，修改同目录树下的 `nboot/main/boot0_main.c` 则不会让这条规则重新编译 Boot0。

同一份 Makefile 的确还写了[编译 A733 的规则](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L164-L170)，它生成的是 `spl-pub/nboot/boot0_sdcard_sun60iw2p1.bin`。区分这两个输出路径，就能解释为什么看到了编译命令，却没有在常规 A7A 目标里找到链接 `libdram` 的步骤。A7Z 的[普通 SD 目标](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L125-L131)也直接复制模板。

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

[板级配置](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L44)和[芯片头文件](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/configs/sun60iw2p1.h#L11)都能看到 FPGA 的定义。公开配置优先走上面的 FPGA 分支。[nboot 的链接规则](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/Makefile#L62-L108)还会选入 `board/a733/libsun60iw2p1_sdcard.a`。这个文件虽然后缀是 `.a`，实际是 ARM 可重定位 ELF。其中同名函数只有 18 字节，等效逻辑如下。

```c
unsigned init_DRAM(int mode, void *buf)
{
    mctl_sys_init(buf);
    chan_init(0);
    return 0;
}
```

所以单独关闭 FPGA 宏也得不到量产路径。把 V0.601 直接追加进现有链接还会遇到 `init_DRAM`、`mctl_sys_init` 重复定义，及 `set_ddr_voltage_ext` 等平台接口缺失。同一套构建里的 A527 倒是把完整的 340 字节入口集成在板级库中。A733 的 SD、NAND、FES、SBOOT 四个公开板级库则都只有上面这段 18 字节实现。判断一个包是否带有完整的 DDR 初始化代码，要看最终选入的对象和实际调用目标。

## 参数指针最终指向哪一组？

[Boot0 头](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46)有一组基础参数和 15 组扩展参数，每组 32 个字。另有一块 2048 字节的 [Bootparam](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L28-L44)，里面的 `ddr_info` 占 512 字节。[boot0_head.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_head.c#L56-L90) 把基础区置零并写入 `DRAM.ext` 标记。这里定义的是打包前的初始布局，运行时怎么选组在这个文件里看不到。公开板级库的弱实现也只返回基础表地址。以下选组、校验和复制行为来自[普通 SD 模板](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)的指令和[选组回放](../analysis/bsp_boot0/parameter_source.csv)。

在这份模板中，板级初始化先调用文件偏移 `0x42e8` 的选组代码。模式 3 用相邻 ADC 参考值的中点划档，再用第一个有效 GPIO 的电平决定是否加 8。非零有效组被复制到头部基础区。接下来 `0x170ba` 处的调用加载独立 Bootparam，`0x170be` 处的调用取出最终指针。简化后相当于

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

例如模拟 ADC 为 608、第一个 GPIO 为低时选中第 2 组，改成高时选中第 10 组。两组在 A7A 上甚至使用不同的 DRAM 类型。若已经存有通过校验的第 1 组，头部即便选中第 2 组，传进去的仍然可以是第 1 组。这个先后关系也解释了为什么只检查 FEX 会漏掉[上次启动保存的数据](07-training.md)。

最后在文件偏移 `0x170c2`，返回的指针被放进 `r1`，`r0` 清零，`0x170c6` 的 `bl` 跳到 `0x2bdc`。这个目的地址与 [V0.601 的 308 字节入口](../analysis/aw601_match.csv)唯一匹配。到这里，源码里的 `init_DRAM(0, buf)` 就和预编译固件里的实际调用接上了。

[怎样在裸镜像中找到这个函数](01-context.md) · [进入 init_DRAM](03-init.md) · [目录](README.md)
