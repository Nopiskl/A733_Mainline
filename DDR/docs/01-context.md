# 01　如何在 A733 的 Boot0 中找到 libdram，并验证每个函数的作用？

普通 SD Boot0 是一段已经链接好的裸二进制，直接打开它只能看到地址和指令。全志另行发布的 `libdram` 却保留了函数名、长度和重定位记录。把这两份文件放在一起，就能先从带符号的目标文件还原函数边界，再回到 Boot0 核对每一条实际跳转。最后用不同的输入执行同一段 ARM 指令，观察它读了什么、改了什么。

## 用来相互印证的材料

| 来源 | 它能回答的问题 |
| --- | --- |
| [Radxa 打包规则](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107)、[普通 SD Boot0](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)、[公开 nboot](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73-L85) | 镜像从哪里来，哪一步调用 DDR 初始化，参数怎样交给它 |
| [sun60iw2p1 的 libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram)、[A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex)、[PRO3](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex)、[PERF1](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/perf1/sys_config.fex) | V0.601 内部的符号、训练镜像和不同板子的原始输入 |
| [Bootparam 结构](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/boot_param.h#L29)、[BSP U-Boot 写回代码](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111)、[PMIC 驱动](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117) | 哪些操作由 Boot0 以外的代码完成，内存布局和电压编码是什么 |
| [DDR54 的寄存器、CINIT 与 PHY 初始化资料](../references/ddr54.md)、[Synopsys 对固件训练的说明](https://www.synopsys.com/articles/firmware-based-training-ddr-ip.html) | 控制器偏移、PHY 的初始化阶段、训练固件和主机如何分工 |
| [全志 A733 硬件指南](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram)、[A7A v1.10 原理图](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4)、PRO3 的 AXP318 电源页和 LPDDR5 第 9 页、[Rayson 手册](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) | 给寄存器和消息里的数字补上实际网络、引脚和器件含义 |
| [V881 参数说明](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param)、[社区 A733 主机代码](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c)、[社区 PMU](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c) | 提供字段命名和算法的对照。某一位在 A733 上是否有效，仍由 A733 指令和输入差分确认 |

[源码版本](../references/sources.csv)固定到提交，[输入清单](../references/inputs.csv)另记每个文件的长度和 SHA-256。这里的普通 SD 模板长 245760 字节，摘要以 `4181b7eb` 开头，V0.601 的 ELF 长 222188 字节，摘要以 `d05bc328` 开头。换成专用 LPDDR5 镜像，连供电常数都可能变，不能沿用这里的文件偏移。

## 逆向环境怎样搭起来？

静态分析用 GNU Arm 工具链的 `readelf`、`objdump` 和 Python 的 pyelftools、Capstone。动态部分用 Unicorn 跑 Thumb 指令。实验环境为 Python 3.12.8、Arm GNU 13.3.1，Python 库的版本在 [requirements.txt](../analysis/requirements.txt)。下列命令记录了从仓库 `DDR/` 目录还原环境和取出两份输入的过程。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r analysis/requirements.txt
arm-none-eabi-gcc -print-libgcc-file-name
& $py -B docs/tools/fetch.py history
& $py -B docs/tools/fetch.py handoff

$root = ".inputs/bsp/u-boot-aw2501"
$lib = "$root/dramlib/sun60iw2p1/spl_libdram/libdram"
$sd = "$root/device-a733/bin/boot0_sdcard_sun60iw2p1.bin"
arm-none-eabi-readelf -h -Ws -r $lib
arm-none-eabi-objdump -dr -j .text.init_DRAM $lib
arm-none-eabi-objdump -D -b binary -m arm -M force-thumb --start-address=0x170ba --stop-address=0x170d0 $sd
```

[取样脚本](tools/fetch.py)按清单校验文件。`history` 包含早期实验用的 12 个输入，`handoff` 补齐 Bootparam、PMU 和 U-Boot 相关源码。两个命令都可带 `--check` 离线核对。

## 先在 ELF 里找函数，再到裸镜像中找相同的实现

`readelf` 显示 `libdram` 是 ARM 可重定位对象。从符号表筛选 `STT_FUNC`，按 `st_shndx` 找到所属代码节。`init_DRAM` 在独立的 `.text.init_DRAM` 中，Thumb 函数符号最低位带有指令集标记。取出机器码时，起点是所属节内的 `st_value & ~1`，长度取 `st_size`。此时反汇编里有些 `bl` 看起来跳到了 0，真正的目标名称写在紧随其后的 `R_ARM_THM_CALL` 记录里。链接完成后，链接器会把这些位置替换成实际的分支距离。

[匹配脚本](../analysis/verify.py)先按 `.rel` 加代码节名称找到相应的重定位表，例如 `.rel.text.init_DRAM`，再用 `r_offset` 减去函数在节中的起点，逐项标记会变的四字节位置，其余每个字节都必须相同。下面是其中比较过程的等价 C 表达。`rel` 已经换算成函数内偏移，只包含本函数中的重定位记录。

```c
bool same_function(const uint8_t *elf, const uint8_t *image, size_t n,
                   const unsigned *rel, size_t nr)
{
    bool skip[n];
    memset(skip, 0, sizeof skip);
    for (size_t i = 0; i < nr; ++i)
        for (unsigned j = 0; j < 4 && rel[i] + j < n; ++j)
            skip[rel[i] + j] = true;
    for (size_t i = 0; i < n; ++i)
        if (!skip[i] && elf[i] != image[i])
            return false;
    return true;
}
```

以 `init_DRAM` 为例，全长 308 字节，76 字节涉及重定位，余下 232 字节在普通 SD 里只命中一次，位于 `0x2bdc`。这个数字是**文件偏移**。这份镜像加载基址为 `0x47000`，对应指令地址 `0x49bdc`。ELF 的节内偏移、Boot0 的文件偏移、运行地址分别有自己的基准。

只匹配函数体还有一个漏洞。恰好被屏蔽的部分包含函数调用，即使内部改调了另一个函数，也能通过上面的比较。因此第二次用 Capstone 按 Thumb 解码镜像中的 `BL` 和 `B.W`，将实际目的地址同被调函数独立命中的位置逐条比较。

| 调用者 | SD 中的指令偏移 | 解出的目标 | 在目标处匹配到的 ELF 函数 |
| --- | --- | --- | --- |
| `init_DRAM + 0x68` | `0x2c44` | `0x4618` | `dram_vol_set` |
| `init_DRAM + 0x8c` | `0x2c68` | `0x10a2c` | `mctl_core_init` |
| `mctl_core_init + 0x0e` | `0x10a3a` | `0x10754` | `mctl_channel_init` |
| `mctl_channel_init + 0x116` | `0x1086a` | `0xe840` | `mctl_phy_init` |
| `mctl_phy_init + 0x50` | `0xe890` | `0x8338` | `dwc_ddrphy_phyinit_G_execFW` |

在这份 SD 模板中，52 个函数里有 46 个唯一命中，12 个固件数据数组也能定位，214 条可独立核对的分支目的地址一致。[逐函数匹配](../analysis/aw601_match.csv)和[逐条跳转](../analysis/aw601_branches.csv)保留了两轮结果。没有唯一命中的短函数，不能只靠相似字节定名。

## 如何知道传进去的某一位到底有没有用？

[trace.py](../analysis/trace.py) 把同一个 ARM 对象同少量平台桩函数及 `libgcc` 链在一起。GCC 采用 `-mthumb -mcpu=cortex-a7 -mfloat-abi=soft -Os -nostdlib -ffreestanding -fno-short-enums`。入口是 `init_DRAM`，代码和数据分别放到 `0x100000` 和 `0x200000`，这些是模拟器里的临时地址。`r0` 置零，`r1` 指向 `0x300000` 的参数区，`sp=0x37fff0`，`lr=0x380001` 使函数返回时能停住。

在函数入口记录寄存器，在参数区区分读和写，在 DDRC、PHY 地址范围记录访问地址、宽度、值和调用者。每次从相同初态开始，只换一个输入。PLL 锁定、PHY 邮箱应答、部分读回值由模型提供。这样能看到 ARM 如何处理成功、失败和某个具体反馈，但 ARM 模拟器没有执行 PHY 内部的 ARC 训练程序。

**例一，电压。** 在 `dram_vol_set` 内看到从参数地址加 `0x58` 取字，还不能说明哪个位在调压。把 `0x4040` 改成 0，三次调用完全相同。只翻转 bit 16，前两次调用的 `r1` 一起由 1080 变为 1200。再读 `r0` 指向的字符串，才知道改动落到了哪两个稳压器。[供电篇](09-power.md)继续跟踪到寄存器和引脚。

**例二，控制器时序。** 把双通道、多频点地址换算到同一组内偏移，再与 DDR54 的寄存器定义对照。[83 个偏移](../analysis/bsp_boot0/ddrc_crosswalk.csv)中有 60 个能对应具体实例、22 个能对应通用定义，余下 1 个未定。向 DMEM 的 `+0x28` 注入 `0x0404`，ARM 随后把 `RANKTMG1` 的 `rd2wr_dr` 从 19 改成 23。[这个差分](../analysis/feedback.csv)同时给出了输入、目标寄存器和变动字段，比只根据函数名猜测训练影响更具体。

**例三，跨启动保存。** 给 72 个 PHY 读数和 8 个 MR 读数各放入可辨认的标记，执行保存代码，再让下一次 Boot0 加载这块数据。若 P0 消息中出现这八个标记，就能区分它们来自扩展区还是 FEX 中重复的一个字节。[两次启动记录](evidence/bootparam.txt)也记录了校验失败和训练失败的不同结果。

这些实验分别由以下命令产生。第一项重建历史轨迹，第二项检查参数与 PHY 写入，第三项比较训练消息并回放两次启动，第四项单独执行普通 SD 镜像的 PMIC 驱动至总线接口。

```powershell
& $py -B docs/tools/check.py --sweep --history
& $py -B docs/tools/training.py
& $py -B docs/tools/handoff.py
& $py -B docs/tools/power.py
```

[目录](README.md) · [Radxa 的 Boot0 如何进入 libdram](02-boot0.md)
