# A733 LPDDR5 初始化

[中文正文](docs/zh-CN/README.md) · [English](README.md) · [源码与手册](references/README.zh-CN.md)

以 Radxa Cubie A7A 和全志 PRO3 为例，Boot0 收到 32 个基本参数。等到内存可以读写时，一部分参数已经被改写，表的后面还可能多出 80 字节训练结果。BSP U-Boot 可以把整个参数块写到卡上，从而改变下一次启动时 PHY 收到的初值。

[Boot0 怎样调用 libdram](docs/zh-CN/02-boot0.md)和 [init_DRAM 的 C 伪代码](docs/zh-CN/03-init.md)沿普通 SD 镜像还原了调用顺序。[逆向环境与函数定位](docs/zh-CN/01-context.md)解释了为什么能把镜像里的地址对应到 V0.601 的函数。

[32 项 LPDDR5 参数表](docs/zh-CN/04-fex.md)逐项列出 PRO3 的输入、读取和回填。改了表却没看到变化的原因，在 [MR 和 TPR 的取值条件](docs/zh-CN/05-mr-tpr.md)里用具体字节说明。[供电篇](docs/zh-CN/09-power.md)则从两条取位指令一直追到 DCDC7、ELDO1、DCDC6 和颗粒引脚。

[社区 U-Boot 的静态表](docs/zh-CN/06-community.md)提前保存了一批初始化值，真正的校准仍然在 PHY 中执行。[训练结果怎样跨启动保存](docs/zh-CN/07-training.md)和[两套 PMU 的功能差异](docs/zh-CN/08-pmu.md)分别解释了哪些值会留下，哪些行为还不能从相同的输入推断。

这里的 ARM 回放使用模拟硬件应答。仓库其他目录中的 [ddr.bin](../u-boot/awbin/a733/ddr.bin) 与 V0.6036 取样一致，具体的电压档和参数取位与 V0.601 有区别。

[控制器对照与实验数据](analysis/README.zh-CN.md) · [Boot0 分析](analysis/bsp_boot0/README.zh-CN.md) · [旧版专题和物料评审](docs/archive/README.md)
