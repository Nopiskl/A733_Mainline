# 01　如何在 A733 的 Boot0 中找到 libdram，并验证每个函数的作用？

[English](../01-context.md) · [中文目录](README.md)

如果手上只有 `boot0_sdcard_sun60iw2p1.bin`，最难的地方其实是确定从哪儿开始看。文件里能搜到 DRAM 的打印字符串，也能看到大片写寄存器的代码，但是哪一段是选参数，哪一段是内存初始化，哪一段已经切换到了训练固件，光看这些字节还分不清。

A733 有一个很有利的条件。全志把已经做好的 Boot0 和一份单独的 `libdram` 都放了出来。前者能回答板子实际会跑到哪条指令，后者能告诉我们这条指令在编译前属于哪个函数。于是可以先挑一个最容易认的入口，把它从头跟到底。

就拿这句代码来说。

```c
dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
```

我最初想查清楚的是，**这里调用的 `init_DRAM` 究竟是哪一个？** 同一个 SDK 里有好几个同名实现。即使函数名和参数都对得上，最后返回的可能一个是容量，另一个永远是零。沿着这个问题往下追，静态反汇编、实际镜像和模拟执行各能解决一部分。

## 用来相互印证的材料

| 来源 | 它能回答的问题 |
| --- | --- |
| [Radxa 打包规则](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107)、[普通 SD Boot0](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin)、[公开 nboot](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73-L85) | 镜像从哪里来，哪一步调用 DDR 初始化，参数怎样交给它 |
| [sun60iw2p1 的 libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram)、[A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex)、[PRO3](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex)、[PERF1](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/perf1/sys_config.fex) | V0.601 内部的符号、训练镜像和不同板子的原始输入 |
| [Bootparam 结构](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/boot_param.h#L29)、[BSP U-Boot 写回代码](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111)、[PMIC 驱动](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117) | 哪些操作由 Boot0 以外的代码完成，内存布局和电压编码是什么 |
| [DDR54 的寄存器、CINIT 与 PHY 初始化资料](../../references/ddr54.md)、[Synopsys 对固件训练的说明](https://www.synopsys.com/articles/firmware-based-training-ddr-ip.html) | 控制器偏移、PHY 的初始化阶段、训练固件和主机如何分工 |
| [全志 A733 硬件指南](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram)、[A7A v1.10 原理图](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4)、PRO3 的 AXP318 电源页和 LPDDR5 第 9 页、[Rayson 手册](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) | 给寄存器和消息里的数字补上实际网络、引脚和器件含义 |
| [V881 参数说明](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param)、[社区 A733 主机代码](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c)、[社区 PMU](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c) | 提供字段命名和算法的对照。某一位在 A733 上是否有效，仍由 A733 指令和输入差分确认 |

[源码版本](../../references/sources.csv)固定到提交，[输入清单](../../references/inputs.csv)另记每个文件的长度和 SHA-256。这里的普通 SD 模板长 245760 字节，摘要以 `4181b7eb` 开头，V0.601 的 ELF 长 222188 字节，摘要以 `d05bc328` 开头。换成专用 LPDDR5 镜像，连供电常数都可能变，不能沿用这里的文件偏移。

## 逆向环境怎样搭起来？

当时我把实验分成了两个部分。先在不执行任何固件的情况下把函数名、代码位置和调用关系对上。等确定了要观察的函数，再用模拟器跑一遍，看看传进去的参数到底落到了哪里。只想知道某个函数有没有被打进 Boot0，做到前半段就够了。要查 `dram_tpr0` 的哪一位影响 ELDO1，就需要后半段。

本机使用 Python 3.12.8 和 Arm GNU Toolchain 13.3.1。Python 环境里只有三个与分析直接相关的库。[固定版本](../../analysis/requirements.txt)中，pyelftools 负责把 ELF 里的符号和重定位记录取出来，Capstone 负责把已经链接好的 Thumb 指令解码，Unicorn 负责实际执行 ARM 代码。GNU 工具链除了提供 `readelf` 和 `objdump`，后面还要用它把库和少量替代函数链接到一起。

下面保留当时的 PowerShell 操作。命令的起点是仓库里的 `DDR/`，也就是同时能看到 `analysis`、`docs` 和 `references` 的那一层。`$lib` 和 `$sd` 分别对应同一套 AW2501 中的独立库和普通 SD 镜像，后面的地址都以这两份文件为准。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r analysis/requirements.txt
arm-none-eabi-gcc -print-libgcc-file-name
& $py -B docs/tools/fetch.py history
& $py -B docs/tools/fetch.py handoff

$root = (Resolve-Path ".inputs/bsp/u-boot-aw2501").Path
$lib = "$root/dramlib/sun60iw2p1/spl_libdram/libdram"
$sd = "$root/device-a733/bin/boot0_sdcard_sun60iw2p1.bin"
arm-none-eabi-readelf -h -Ws -r $lib
arm-none-eabi-objdump -dr -j .text.init_DRAM $lib
arm-none-eabi-objdump -D -b binary -m arm -M force-thumb --start-address=0x170ba --stop-address=0x170d0 $sd
```

这里的 [fetch.py](../tools/fetch.py) 只是把固定版本的文件放到 `.inputs` 对应目录，再按清单核对长度和哈希。`history` 里有静态匹配和参数回放需要的 12 份输入。`handoff` 补齐后面要用到的 BSP U-Boot 和社区 PMU 源文件。已有文件可以用 `--check` 离线核对。这样做是因为同一个 `boot0_sdcard_sun60iw2p1.bin` 文件名在不同发行包中未必对应同一段代码。

## 为什么几个不同的函数，地址居然都是 1？

先看 `readelf -Ws` 的实际输出。截取几行，这里保留了数值、大小、节号和符号名。

```console
 Num:    Value  Size Type    Bind   Vis      Ndx Name
 318: 00000001    18 FUNC    GLOBAL DEFAULT   60 mctl_core_init
 352: 00000001   324 FUNC    GLOBAL DEFAULT   10 dram_vol_set
 360: 00000001   424 FUNC    GLOBAL DEFAULT   56 mctl_channel_init
 381: 00000001   308 FUNC    GLOBAL DEFAULT   68 init_DRAM
```

乍一看四个函数好像都在地址 1。再看 `Ndx`，它们实际分属四个代码节。`readelf -h` 给出的文件类型是可重定位对象，链接器还没替这些节安排最终位置。全志编译时把不少函数分到了独立的 `.text.函数名` 节中，所以它们完全可以都从各自节的第一个字节开始。

那为什么显示 1？这是 Thumb 函数符号的最低位标记。拿 `init_DRAM` 来说，先按 `st_shndx=68` 找到 `.text.init_DRAM`，再用 `st_value & ~1` 得到节内起点 0，从这里取 `st_size=308` 个字节。这样拿到的才是这个入口的代码和节内常量。直接拿 1 当作整个 ELF 的文件偏移，会从 ELF 文件头里取到一段完全无关的内容。

在模拟执行时，最低位又有用处。读取函数体、匹配代码和报告指令地址时取偶地址，调用 `emu_start` 进入 Thumb 代码时把最低位置回 1。同样的地址看起来有时差 1，原因就在这里。

## 直接把 308 个字节拿到 Boot0 里搜，为什么会搜不到？

用 `objdump -dr -j .text.init_DRAM` 看入口中间的一条调用，原始输出是这样的。

```asm
8a:  4620        mov   r0, r4
8c:  f7ff fffe   bl    0 <init_DRAM>
     8c: R_ARM_THM_CALL  mctl_core_init
90:  b948        cbnz  r0, a6 <init_DRAM+0xa6>
```

如果只读到 `bl 0 <init_DRAM>`，很容易以为这个函数又调用了自己。这里最有价值的恰好是下一行。它告诉链接器，偏移 `0x8c` 处这条指令将来要调用 `mctl_core_init`。目标还没安排地址，机器码里自然也没有最终的跳转距离。这就是反汇编命令保留 `-r` 的原因。

等这段代码进入普通 SD Boot0 后，截取相同的三条指令。

```powershell
arm-none-eabi-objdump -D -b binary -m arm -M force-thumb --start-address=0x2c66 --stop-address=0x2c70 $sd
```

```asm
2c66:  4620        mov   r0, r4
2c68:  f00d fee0   bl    0x10a2c
2c6c:  b948        cbnz  r0, 0x2c82
```

前面的 `4620` 和后面的 `b948` 都还在，中间四个字节已经改变。原地进行的条件跳转还在同一个函数里，前后距离没变。跨函数的调用则要等最终摆放位置确定，再由链接器算出距离。除了调用，某些常量池里的绝对地址也会在链接时改变。

这里为了便于比较，已经列出了最终命中的位置。**一开始并不知道 `0x2c66` 在哪里。** 我用 [verify.py 的 objects 和 find](../../analysis/verify.py#L29-L65) 先构造一份带标记的函数体。在 `.rel.text.init_DRAM` 中读出每个 `r_offset`，减去函数在本节内的起点，得到需要暂时跳过的位置。这批对象中遇到的 `R_ARM_ABS32`、`R_ARM_THM_CALL` 和 `R_ARM_THM_JUMP24` 都占四个字节。其余部分仍要求逐字节相等，包括函数内部的比较、移位、掩码和立即数。

下面用 C 写出在一个候选位置做比较的逻辑。`image` 指向镜像中某个候选起点，`rel` 里已经是相对本函数的偏移。把这个比较沿镜像滑动，就能找出所有可能的起点。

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

在这份 SD 模板中，52 个函数里有 46 个唯一命中，12 个固件数据数组也能定位，214 条可独立核对的分支目的地址一致。[逐函数匹配](../../analysis/aw601_match.csv)和[逐条跳转](../../analysis/aw601_branches.csv)保留了两轮结果。没有唯一命中的短函数，不能只靠相似字节定名。

### 有两个地方长得一样，怎么知道主程序实际用的是哪一个？

最好的例子恰好是 `mctl_core_init`。它只有 18 字节，其中两处跳转各占 4 字节，暂时去掉以后只剩 10 字节能比较。普通 SD 模板在 `0x10a2c` 唯一命中，[UFS 模板](../../analysis/bsp_boot0/entry_evidence.txt)却在 `0x10a44` 和 `0x167be` 都命中了。只看匹配数字，UFS 的确比 SD 少了一个唯一定位的函数。

这时候换个方向，从已经确定的调用者往下找。UFS 的 `init_DRAM` 位于 `0x2bf0`，加上刚才的 `0x8c`，得到 `0x2c7c`。解码这里的调用，目的地址是 `0x10a44`。于是知道这条路径选中了第一个候选。第二处为什么相同，还需要其他调用点去解释。

回到 SD，`0x10a2c` 处的整个函数只有下面几条指令。

```asm
10a2c:  push    {r4, lr}
10a2e:  mov     r4, r0
10a30:  bl      0x108fc
10a34:  mov     r0, r4
10a36:  ldmia.w sp!, {r4, lr}
10a3a:  b.w     0x10754
```

`r4` 先把传进来的参数指针存好，等 `mctl_sys_init` 返回再取出来。最后一条是 `b.w`，它之前已经恢复了调用者的返回地址。`mctl_channel_init` 结束时会直接回到上层。还原成 C 就是下面这两句。

```c
mctl_sys_init(p);
return mctl_channel_init(p);
```

这也解释了分析脚本为什么同时解码 `bl` 和 `b.w`。如果只搜 `bl`，跟到这里就会把负责控制器和 PHY 的整个分支漏掉。至于 214 这个数字，它统计的是镜像中能独立核对的分支位置。一条放在循环里的指令只计一处，运行时却可能执行四次。

## 如何知道传进去的某一位到底有没有用？

到了这里，已经知道 `init_DRAM` 从哪里调用了哪些函数。还有一个问题，看到 `ldr r3, [r0, #0x58]`，只能说明取过一个 32 位字。这个字究竟用到了哪些位，经过几次转手后会写到哪里？这时候执行一遍比继续手算每条条件跳转容易得多。

### 为什么已经有 Boot0，还要把 libdram 单独链接一次？

因为这两种实验要保留的东西不一样。研究选组时，实际代码只在 Boot0 里，必须跑那份镜像。研究 `libdram` 内部时，如果每改一个参数都先模拟整个启动过程，串口、存储器、时钟和其他外设都会参与进来。单独链接的好处是可以从 `init_DRAM` 第一条指令开始，而且每个函数仍然有名字。

[compile_arm](../../analysis/trace.py#L95-L129) 在临时目录生成一个很小的 `external.c`。里面的 `memcpy` 和 `memset` 真正复制、填充数据，串口打印和延时可以直接返回。以电压接口为例，当时给库提供的函数体就只有这么多。

```c
int set_ddr_voltage_ext(const char *name, int mv, int flag)
{
    return 0;
}
```

为什么返回 0 就够了？因为在这个实验里要观察的是**谁调用了它，调用时传了什么**。模拟器在进入函数的第一条指令之前，已经从 `r0` 指向的字符串取到稳压器名称，从 `r1` 取到毫伏数，从 `r2` 取到使能参数。返回 0 让调用者沿成功路径继续。由此能得到 `eldo1 1080 mV`，但还算不出实际写入的 `0x17`。要看后者，[另一份回放](../tools/power.py)直接执行普通 SD 里的原驱动，把模拟边界挪到 PMIC 总线读写处。

编译时原库的 Thumb 指令保持不变，链接器负责安放代码、补上调用距离，并从 `libgcc` 补齐运算辅助函数。下面是 [compile_arm](../../analysis/trace.py) 在临时目录里做的那一步。`external.c` 也是这个函数生成的。只要想复现实验，运行文末的脚本就够了，单独在仓库根目录敲这一行会找不到临时文件。

```powershell
arm-none-eabi-gcc -mthumb -mcpu=cortex-a7 -mfloat-abi=soft -Os -nostdlib -ffreestanding -fno-short-enums "-Wl,-z,noexecstack,-e,init_DRAM,-Ttext=0x100000,-Tdata=0x200000" external.c $lib -lgcc -o host.elf
```

`-mcpu=cortex-a7` 在这里约束的是这批 32 位 Thumb 实验代码的编译目标。它不能用来判断 A733 的主核型号。`0x100000` 和 `0x200000` 也是为了在模拟器里把代码与数据分开放置，跟 Boot0 的 `0x47000` 加载地址没有关系。

### 怎样把一次真实调用摆到模拟器里？

从前面那条 `init_DRAM(0, buf)` 出发就够了。先把 ELF 中可加载的段放进模拟内存，把选中的 32 个小端字放到 `0x300000`，后面保留可写空间给扩展数据。然后在 [run 函数](../../analysis/trace.py#L276-L290)里设置调用现场。

| 位置 | 放入什么 | 为什么需要它 |
| --- | --- | --- |
| `r0` | 0 | 对应 Boot0 明确传入的第一个参数 |
| `r1` | `0x300000` | 模拟的 `buf`。同一份库里读到 `p+0x58` 时，访问的是 `0x300058` |
| `sp` | `0x37fff0` | 平台调用和函数局部变量所用的栈 |
| `lr` | `0x380001` | 给顶层函数安排一个返回地址，回到 `0x380000` 即停止模拟 |
| `pc` | 重新链接后的 `init_DRAM` 入口 | 用带 Thumb 标记的入口开始执行，正常返回后再从 `r0` 取 MiB 数 |

如果直接运行，很快就会遇到一个问题。代码打开 PLL 后一直等锁定，内存中的状态位永远不会自己改变。把所有读取统一改成 1 又会造成别的错误，因为有的状态要等置位，有的要等清零，另一些要等它跟刚写进去的请求相同。

所以 [io 回调](../../analysis/trace.py#L222-L274)同时看访问地址和当前执行的函数。比如只有 `_ccm_set_pll_ddr_clk` 正在读取 `0x02002020` 且锁定检测已经使能时，模型才补上 bit 28。读 `SWSTAT` 时，把相邻 `SWCTL` 的请求位反映回来。轮到 `G_execFW` 时，再模拟邮箱的状态变化，正常实验给 `0x07`，失败实验给 `0xff`。原函数里面的轮询、分支和提前返回仍然由 ARM 指令决定。

这也是看回放结果时最重要的一个区别。**如果某个值是我们提供给模型的，它只能用来说明软件收到这个值以后怎么办。** 例如模拟器报告了训练成功，最多能据此研究成功以后库如何修改控制器。原厂固件实际怎么找到采样点，这个实验没有执行到。

### 一次运行产生那么多条记录，怎样从中找到有用的几行？

以 A7A 第 2 组为例，`lp5_calls.csv` 的 `after_mmio_seq` 表示进入一个函数前，模型已经观察到了多少次外设访问。`lp5_mmio.csv` 中的 `seq` 用的是同一个计数器。所以两份表可以交叉着看。

前四次访问属于 `init_DRAM`，依次在 `0x03000160` 和 `0x03000168` 做读改写。接下来 [调用记录](../../analysis/lp5_calls.csv#L4-L14) 中 `dram_vol_set` 和三次 `set_ddr_voltage_ext` 前面全是 4。它们当然已经执行了，只是在这个模型里调压接口直接返回，期间没有新的外设访问。到了 [第 5 次访问](../../analysis/lp5_mmio.csv#L2-L9)，执行者已经换成 `mctl_sys_init`。

如果某两个 `seq` 之间隔了几万次，也不代表日志丢失。像装载 IMEM 这样的连续写入，脚本把大量 PHY 访问合并到[按函数、频点和宽度统计的表](../../analysis/lp5_phy.csv)，而邮箱和关键反馈仍逐项保留。反过来找指令时，用 `function` 和 `fn_offset` 就能回到原来 ELF 的对应代码节，不必再把模拟器地址换成 SD 的文件偏移。

### 最后怎样把“看起来像”变成可以核对的结论？

我一般会保留一个完全不动的输入，再从同一份初始内存单改一个条件。下面三个例子分别追到了函数参数、控制器寄存器和下一次启动。

**例一，电压。** 在 `dram_vol_set` 内看到从参数地址加 `0x58` 取字，还不能说明哪个位在调压。把 `0x4040` 改成 0，三次调用完全相同。只翻转 bit 16，前两次调用的 `r1` 一起由 1080 变为 1200。再读 `r0` 指向的字符串，才知道改动落到了哪两个稳压器。[供电篇](09-power.md)继续跟踪到寄存器和引脚。

**例二，控制器时序。** 把双通道、多频点地址换算到同一组内偏移，再与 DDR54 的寄存器定义对照。[83 个偏移](../../analysis/bsp_boot0/ddrc_crosswalk.csv)中有 60 个能对应具体实例、22 个能对应通用定义，余下 1 个未定。向 DMEM 的 `+0x28` 注入 `0x0404`，ARM 随后把 `RANKTMG1` 的 `rd2wr_dr` 从 19 改成 23。[这个差分](../../analysis/feedback.csv)同时给出了输入、目标寄存器和变动字段，比只根据函数名猜测训练影响更具体。

**例三，跨启动保存。** 给 72 个 PHY 读数和 8 个 MR 读数各放入可辨认的标记，执行保存代码，再让下一次 Boot0 加载这块数据。若 P0 消息中出现这八个标记，就能区分它们来自扩展区还是 FEX 中重复的一个字节。[两次启动记录](../evidence/bootparam.txt)也记录了校验失败和训练失败的不同结果。

这些实验分别由以下命令产生。第一项重建历史轨迹，第二项检查参数与 PHY 写入，第三项比较训练消息并回放两次启动，第四项单独执行普通 SD 镜像的 PMIC 驱动至总线接口。

```powershell
& $py -B docs/tools/check.py --sweep --history
& $py -B docs/tools/training.py
& $py -B docs/tools/handoff.py
& $py -B docs/tools/power.py
& $py -B docs/tools/lp5_timing.py
& $py -B docs/tools/lp5_scan.py
& $py -B docs/tools/pro3_parameters.py
```

第五项 [lp5_timing.py](../tools/lp5_timing.py) 在模拟运行时，只替换 CH0 四组时序计算用到的同一个常数。对比两次运行，[CH0 的两个字段一起变，CH1 保持不变](03-init.md#timing)。这就把一条 `movs r0, #42` 指令和两个具体的控制器字段联系起来了。

最后两项适合用来回答具体问题。比如看串口只知道 `init_DRAM` 返回了 0，到底是哪一步出了问题？[lp5_scan.py](../tools/lp5_scan.py) 让同一份代码分别遇到 PMU 失败、地址别名和最后读写校验失败，记录每次进入 `mctl_core_init` 时的参数和该轮走过的频点。`return_MiB` 等末尾统计项是整次 `init_DRAM` 的结果，同一次启动的各行共享这些数值。[六组运行记录](../evidence/lp5-scan.csv)里，一次启动可以占多行。找出最先失败的那一行，再看有没有下一次尝试，就知道为什么同一个错误有时会让整个启动失败，有时只会让程序减少 Rank 重试。

再比如，`dram_mr2` 是谁改的？[pro3_parameters.py](../tools/pro3_parameters.py) 把观察范围缩小到传给 `init_DRAM` 的前 128 字节，在每次访问时用当前 PC 减去所属函数起点。打开[参数记录](../evidence/pro3-parameters.csv)找到第 10 号槽，`read_sites` 是去重后的读指令位置，`write_sites_and_values_in_order` 按执行顺序保留每一次写。于是能看到同一条 `+0x5d4` 的指令出现八次。即使有七次写入前后恰好相同，也能知道它执行了几次。最后一列只在 TPR10 行出现，取自每轮进入 G 时 CPU 地址 `0x0a9b0010` 的半字。它把 RAM 里的配置和送给 PMU 的实际步骤连到了一起。最后三份脚本默认逐字比较已有记录，带 `--csv` 则把新结果输出到终端。

[目录](README.md) · [Radxa 的 Boot0 如何进入 libdram](02-boot0.md)
