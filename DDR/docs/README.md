# A733 DRAM 初始化与 Rayson 适配交接

**2026-12-31 的工作区快照** · 全志 A733 / sun60iw2p1 · AW2501 普通 Boot0 · libdram V0.601 · Rayson RS1G32LO5D2FDB-31BT

接手时先回答两个问题。**本次启动实际送入库的是哪 32 个词？这块 PCB 的供电、引脚和 DRAM 协议能否使用这组值？** 第一个问题已能在离线环境复现选参、缓存和 ARM 端行为。第二个问题需要目标板资料和实测。

[训练对照实验](08-replay.md#training) · [逐组访问](evidence/training-paths.csv) · [逐地址回读](evidence/tpr6.csv) · [MR14 条件组合](evidence/training-mr14.csv)

**当前进度到单频候选表和 ARM 离线验证为止。** 两份 FEX 都是独立的 `[dram_para]` 配置段。没有把它们合入正式 BSP，未生成该颗粒的可烧录镜像，未运行真实 PHY 固件，未做上电、训练、压力或温度验证。不能以模拟返回 4096 MiB 放行硬件。

## 开始工作

| 接手任务 | 先看 | 产物或下一步 |
| --- | --- | --- |
| 只想弄清做过什么 | [01 工作区、历史问题和结论](01-context.md) | 版本、资料边界、问题索引、结论修正 |
| 查 Boot0 到底执行了谁，为什么改表没生效 | [02 BSP 打包、链接、选组和 Bootparam](02-boot0.md) | 先核实启动介质、模板、头部、缓存和最终 `buf` |
| 读懂 `init_DRAM`、还原控制器或 PHY | [03 调用链与 Synopsys 对照](03-init.md) | 主机伪代码、DDRC、PHY、反馈、DFI、DFS、返回 |
| 查某个 FEX 字段 | [04 参数总表与电气配置](04-fex.md) · [05 MR 和 TPR 详解](05-mr-tpr.md) | 查 32 个词的输入、偏移、使用者和证据 |
| 在目标板上继续物料适配 | [06 Rayson 评审与验证计划](06-rayson.md) | 优先确认 MR8、R10、ZQ、供电和 DQ/CA 线序 |
| 对比主线、社区实现、寄存器表 | [07 U-Boot 与其他库版本](07-uboot.md) | 分开看控制器、训练固件、板级表和启动封装 |
| 核对 PRO3 / A7A 供电、Radxa 发行版本 | [09 电源和镜像](09-power.md) | 分清图纸标称、库请求、PMIC 设定和实测，核对 VDD2L、VDDQ |
| 查 32 项里哪些能改、会被覆盖或跳过 | [10 V0.601 逐项分析](10-parameters.md) | 多频、单频、LPDDR4 对照，MR14 来源与训练后回读 |
| 看社区如何完成训练 | [11 ARM 和 ARC 固件](11-training.md) | CA 搜索、WCK/CK 对齐、眼图与 156 个地址的对应关系 |
| 找讨论中的解释和修正 | [12 讨论问答](12-discussion.md) | V881 文档边界、固定参数的设计取舍、训练能纠正什么 |
| 判断能否直接替换全志训练固件 | [13 PMU 接口与兼容性](13-pmu-compat.md) | 对比九轮消息、内部常量、步骤掩码与反馈位置 |
| 追踪训练结果如何传到下一次启动 | [14 Bootparam 保存与复用](14-bootparam.md) | 两份参数副本、80 字节扩展区、SD 写入、缓存失效与写入失败 |
| 复跑已有工作，收集新证据 | [08 复现、数据说明与排障](08-replay.md) · [记录模板](experiment-template.md) | 本地只读校验、成功和失败回放、单位扰动、历史回归 |

### 当前候选

- [带注释 FEX](../work/RS1G32LO5D2FDB-31BT.fex) 记录条件和采用原因。[无注释 FEX](../work/RS1G32LO5D2FDB-31BT-no-comments.fex) 保留同样 32 个输入词，十六进制前导零允许不同。
- 单封装 4 GiB，两个 x16 通道，每通道一个 Rank。暂按 LPDDR5 的 `type=9` 分支，WCK 1800 MHz，CK 450 MHz，目标 3600 MT/s。仅 P0。颗粒手册的速率等级为 6400 Mb/s/pin。
- 以 [Cubie A7A 的海力士 4 GB 组](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L261) 为参考，只改了 `clk`、`tpr2`、`tpr3`、`tpr13`。14 个 MR 输入全部沿用。当前 `tpr3=0x3200` 的 DCDC6 请求为 500 mV，板上电源归属和允许范围仍需确认。
- **首要缺口**是目标板原理图或网表、实物料号与版本确认、启动介质及实际 Boot0，随后才是上板串口和训练后数据。现有材料中没有可证明这块板已经跑通的记录。

### 先运行一个不会改写历史结果的检查

从仓库的 `DDR/` 目录执行，系统 Python 3.12 即可做第一步。第二步需要 ARM GCC 和 Python 依赖，详见 [复现说明](08-replay.md)。

```powershell
python -B docs/tools/check.py
python -m pip install -r analysis/requirements.txt
python -B docs/tools/fetch.py replay
python -B docs/tools/check.py --replay
```

成功路径期望一次核心初始化、一次 G、零条 DFS、返回 4096 MiB。首次 PMU 模拟应答改成 `0xff` 后期望返回 0，跳过 DFI 和保存。外部电源函数是桩，邮箱与硬件状态由脚本提供。

## 两条基线要分开

| 工作对象 | 输入 | 典型结果 |
| --- | --- | --- |
| [旧分析的 lp5](../analysis/cases.csv) | A7A `[dram_para2]`，长鑫 8 GB，`para2=0x1001`、`tpr13=0x65` | 8192 MiB，四次 G，75 条 DFS |
| [本次 Rayson](evidence/reads.csv) | 以 A7A `[dram_para7]` 为参考，`para2=1`、`tpr13=0x61` | 4096 MiB，一次 G，零条 DFS |

## 证据怎样使用

| 标识 | 能回答 | 仍需补证 |
| --- | --- | --- |
| 手册 | 该文档明确列出的组织、限制、位定义 | 文档冲突、未列字段和板上实际装料 |
| 源码 | 指定仓库和提交中实际写出的逻辑 | 该代码有没有进入某个镜像 |
| 静态 | ELF 符号、重定位、Thumb 指令、镜像匹配 | 特定启动走的分支和芯片的实测状态 |
| 回放 | 受控输入下原 ARM 指令的访问、计算、条件和回写 | PMU 内部算法、真实电源、电气裕量 |
| 参考或推断 | 跨资料对应、继承的初值和可验证假设 | 要求补充匹配版本的规格、目标板资料或实测 |

[参数矩阵](evidence/matrix.csv) · [参数读取点](evidence/reads.csv) · [训练前消息](evidence/dmem.csv) · [双通道寄存器](evidence/controller.csv) · [参数差分](evidence/changes.csv) · [96 位电气差分](evidence/phy-bits.csv)

## 下一轮实验

从[公开参考资料](../references/README.zh-CN.md)确认代码版本，保留板号、BOM、引脚映射、镜像哈希和本次启动实际使用的 32 个词。复现时区分静态分析、ARM 回放和实板记录。对照 [06](06-rayson.md) 检查供电和协议，再用[记录模板](experiment-template.md)归档每次实验。所有命令从 `DDR/` 运行。

[中文首页](../README.zh-CN.md) · [English guide](en/README.md) · [实验输入清单](../references/inputs.csv)
