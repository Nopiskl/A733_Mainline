[入口](../zh-CN/README.md) · [32 词与电气](04-fex.md) · [下一章 Rayson](06-rayson.md)

# 05 MR、TPR 的含义与验证依据

MR 是 DRAM 的模式寄存器。FEX 只提供其中若干输入槽，库可以补位、复制、改变，或完全不读某个槽。TPR 是这版全志主机代码使用的一组参数字，混合了供电、映射、训练和频率策略。**知道参数的用途、知道库发送了什么、知道目标板的最佳数值，是三件不同的事。**

本章默认使用 Rayson 单频输入。[多板型逐项对照](10-parameters.md)覆盖 LPDDR4、LPDDR5，另见[供电解码](09-power.md)、[参数为什么被覆盖](12-discussion.md#fixed)和[训练回读实验](08-replay.md#training)。

## 1. MR 的证据链

1. 颗粒特有信息以 [Rayson 手册](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) 第 14～16 页为起点。该手册只列部分字段。
2. 查 [Synopsys CINIT 的 LPDDR5 分支](../../references/ddr54.md#dwc-cinit-phyinit-setuserinput-lpddr54) 的移位与拼接，配合 [时序计算](../../references/ddr54.md#dwc-ddrctl-cinit-jedec-lpddr) 和 [延迟编码](../../references/ddr54.md#dwc-ddrctl-cinit-pre-cfg)。通用 SDK 对应的是标准字段，无法单独证明全志何时使用它们。
3. 追踪 `mctl_com_set_channel_timing`、`lpddr5_phyinit_F_loadDMEM` 和 G 启动前快照。[读取点](../evidence/reads.csv) 与 [独立扰动](../evidence/changes.csv) 给出 ARM 侧因果证据。训练消息槽名称还与社区 [pmu_message_block](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L211) 交叉核对。
4. 最后一层需要实际 PMU 执行、MRW/MRR 记录及目标板裕量。下表 `DMEM+` 是 **G 前字节偏移**。`×4` 表示四个消息槽字节，不能据此算 Rank 或通道数。

| MR | 当前输入 → 消息 | DMEM+ | 含义、位域和判断依据 |
| --- | --- | --- | --- |
| 0 | 0，槽未读 | — | 颗粒能力。手册列出 NT ODT 行为、预加重、DFE 等能力 |
| 1 | 0 → `80×4` | `5a` | `[7:4]` 写延迟编码，`[3]` CK 模式。手册第 14 页列的是低位特性支持，不能用它直接推出 `0x80` |
| 2 | 0 → `88×4` | `5e` | `[3:0]` RL/nRTP，`[7:4]` nWR。8 为编码，不能直接读成 8 个 CK |
| 3 | `06 → 06×4` | `62` | `[2:0]` PDDS=6，`[4:3]=00` 选 BG，`[5]=0` WL Set A，`[7:6]` 两个 DBI 开关均关。手册直接支持 BG，PDDS 档继承 |
| 4 | 0，槽未读 | — | 温度、刷新相关状态，当前无该输入的使用证据 |
| 5、6 | 0，槽未读 | — | 厂商、版本信息由颗粒返回。手册标 MR5=`ff` Micron 和 MR6=`07`，有待实读，勿填入 FEX 占位 |
| 11 | `12 → 12×4` | `6a` | `[2:0]` DQ ODT=2，`[3]` NT ODT=0，`[6:4]` CA ODT=1，`[7]` CS ODT OP=0。还被 C 的 PsLoop 读取 |
| 12 | `44 → 44×4` | `6e` | `[6:0]` CA Vref 编码，`[7]` VBS=0。0x44 不表示 68 mV |
| 13 | `00 → 00×4` | `72` | `[1:0]` thermal offset，`[2]` VRO=0 正常工作，`[5]` DMD，`[7]` Dual VDD2。供电方案需板级确认 |
| 14、15 | 仅有 MR14=`34` → 两组 `34×4` | `76 / 7a` | 低、高数据字节 Vref，主要编码 `[6:0]`。本路径两组同初值。MR14 还含 `[7]` VDLC |
| 16 | `00 → 00×4` | `7e` | `[1:0]` FSP-WR、`[3:2]` FSP-OP、`[5:4]` CBT、`[6]` VRCG。初始为 FSP0，保存过程还切换 |
| 17 | `06 → 06 2e 06 2e` | `82` | `[2:0]` SoC ODT，`[3/4/5]` 对应 CK/CS/CA 的 ODT 禁用控制，`[7:6]` ODTD。与 `dx_odt` 编码空间不同 |
| 22 | `00 → 00×4` | `96` | `[5:4]` 写、`[7:6]` 读 Link ECC 均关闭，手册第 16 页。此处不推论颗粒内部纠错机制 |

[完整的消息块摘录](../evidence/dmem.csv) 中还有 FEX 未列的槽，例如 MR10/18/19/20/28 分别为 `54/1c/10/02/04` 重复四次。FEX 没列出 MR8、MR27、MR57 也不意味着颗粒缺少这些能力寄存器。消息中的 MR27 字节、颗粒 MRR 结果和控制器 RFM 配置应分开解释。

### 三个最容易误读的实例

```c
// V0.601 当前 LP5 路径的等效伪代码，MR 输入按本例单字节处理
p->mr1 |= 0x80;                     // mctl_com_set_channel_timing + 0x5c8
p->mr2 |= 0x88;                     // 同函数 + 0x5d0
// LP5，pstate 表示当前 PHY 频点，P0 是频点 0。只描述两组消息字节的来源。
bool flag31 = p->tpr1 & BIT(31);
bool flag29 = p->tpr10 & BIT(29);
if (flag29 || (flag31 && pstate != P0)) {
    fill4(msg->mr14, p->mr14);
    fill4(msg->mr15, p->mr14);
} else if (flag31) {
    copy4(msg->mr14, buf + 0xc8);
    copy4(msg->mr15, buf + ((p->tpr10 & BIT(31)) ? 0xc8 : 0xcc));
} // 两位都清零时跳过这段填充
uint16_t pair = p->mr17 | (p->mr17 << 8) | 0x2800;
store_pair_twice(msg->mr17, pair);  // lpddr5_phyinit_F_loadDMEM + 0x1fa 附近
```

- MR1、MR2 从零变为 `80/88`。仅改 clk 为 2400 后消息仍为 `80/88`，数据率从 3600 变 4800。改 MR1 或 MR2 的最低位后分别见 `81`、`89`。说明是按位合入，不能把输入作自动覆盖字段随意填。
- 按通用 CINIT 的 x16、4:1、Set A、读 DBI 与链路 ECC 关闭、DVFSC 关闭条件，写延迟编码 8 对应 WL 7，读编码 8 对应 RL 13，nWR 编码 8 对应 21。该参考实现的 3733 档通常取更小编码，见 [默认 RL](../../references/ddr54.md#dwc-ddrctl-cinit-jedec-lpddr)、[nWR 编码](../../references/ddr54.md#dwc-ddrctl-cinit-pre-cfg)、[RL 编码](../../references/ddr54.md#dwc-ddrctl-cinit-pre-cfg)。这说明需核对延迟、控制器和 PMU 设置能否配套。仅凭通用表不修改全志固定值。
- 改 MR14 为 `35` 时 `+0x76…+0x7d` 八个字节一起变化。改 MR17 为 `07` 时得到 `07 2f 07 2f`。这些结果只对应本次 ARM 构造消息。FSP 是 DRAM 内部的一套工作点设置，Pstate 是 PHY 频点，两者编号不能直接互换。

## 2. TPR 按实际读点解释

### tpr0、tpr3 与供电、线序

静态证据来自 `dram_vol_set+0x90` 以下的类型 9 分支。程序先提取 `tpr3[15:8]`，乘 10 得到 mV，零编码回退到 500。`tpr0[16]` 在该分支选择另外两路的 1080 或 1200。`tpr3[20]` 改变三路通道组合。以下全是程序调用参数，实验没有真实设置电源。

| 输入变化 | 观察到的顺序 |
| --- | --- |
| 基准 `tpr0=0x4040, tpr3=0x3200` | DCDC7 1080，ELDO1 1080，DCDC6 500 |
| 仅 `tpr0=0` | 与基准相同，bit 6、14 的实际作用未定 |
| 仅 `tpr0=0x14040` | DCDC7 1200，ELDO1 1200，DCDC6 500。仅用于模拟对照 |
| 仅 `tpr3=0` 或 `0x3800` | 第三路 DCDC6 分别请求 500、560 |
| 仅 `tpr3=0x103200` | DCDC8 1080，ELDO2 1080，ELDO1 500 |

`tpr3[19:16]` 还被 `mctl_phy_set_data_remapping+0x122` 和 `ddrphy_phyinit_C_initPhyConfig+0x122` 读取。将 `0x3200` 改为 `0x13200`，P0 数据映射函数的 26 个 CSR 写值发生变化。类型 9 所见分支区分等于 1 和其余情况。不能把该字段任意解释为 16 张映射表，或将一整词作为电压替换。先用目标网表逐根核对。

### tpr1、tpr10 与训练结果

| 位 | 已证实的行为 | 限制 |
| --- | --- | --- |
| `tpr1[31]` | 置位使 `save_phy_2d_training_result` 从一次变零次。F 装载时也会判断 | 仍启动 G，不能断言 PMU 内部所有训练均被跳过 |
| `tpr10[28:16]` | F 入口提取 13 位 SequenceCtrl，写到 DMEM `+0x10` 小端半字。`0x325f0000 → 0x125f`。掩码为零时填 `0x031f` 并更新参数 | 社区 [标志解释](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L85) 可用作假设，不能证明厂商固件逐位语义 |
| `tpr10[29]` | 置位使本例 F 取 MR14 作为两组初值，并配合 tpr1 允许保存。清零会走读取扩展 PHY 值的分支 | 只清该位仍启动 G。不能把已有结果当作新颗粒输入 |
| `tpr10[30]` | 保存后为 0 时清 bit 29，为 1 时保留。本例 `325f0000 → 125f0000`，对照 `725f0000` 保持 | 保存写 RAM。持久化另有后续流程 |
| `tpr10[31]` | 时序、F 和 PIE 分支读取。部分长鑫组取 `b25f0000` | 物理模式含义未完整恢复，不等同于 tpr1 最高位 |

`save_phy_2d_training_result` 读 72 个半字，各取低 7 位，按字节打包到 18 个 u32，存入 `buf+0x80…0xc7`。LP5 还观察到向两通道写 MR16=`0x05`，按通道与 Rank 读取 MR14、15，分别打包到 `buf+0xc8`、`+0xcc`，再写 MR16=`0x04`。`tpr10[29]=0` 时 PHY 有 72 个写值依赖扩展区，F 对 MR 的来源还受 `tpr1[31]` 影响。旧回放扩展区初始为零，清 bit 29 出现的零字节不能当作训练结果。[PRO3 标记值回放](10-parameters.md#mr14)验证了表、扩展区和跳过填充三条路径。

### tpr2、tpr13 与频点、扫描、容量

`tpr13[2]=1` 时走多频，`tpr2` 从低字节到高字节对应 P0…P3，每字节低五位有效。打印时钟可按下式复算。

```python
code = (tpr2 >> (8 * pstate)) & 31
mhz = 4 * dram_clk // (code + 1)
```

| clk 与 tpr2 | P0/P1/P2/P3 的 MHz | G 的实际顺序与消息 |
| --- | --- | --- |
| `2400, 0x170b0703` | 2400 / 1200 / 800 / 400 | 多频顺序 P1、P2、P3、P0 |
| `1800, 0x11080503` | 1800 / 1200 / 800 / 400 | 消息数据率依次 2400、1600、1600、3600 |
| `1800, 0`，DFS 关闭 | 单频 1800。本路径没读分频表 | 仅 P0，3600。不能在此套多频公式 |

F 对消息数据率使用 1600 下限，P3 的 400 MHz 不会写入 800。[各频点字节差异](../../analysis/dmem_deltas.csv) 可复核。开多频前必须同时准备合适的表、PMU 参数和各频点验证。

| tpr13 字段 | 本次实际证据 |
| --- | --- |
| bit 0 | 1 跳过 `auto_scan_dram_config`，0 进入自动探测，PHY 训练是另一步 |
| bit 2 | 0 单频。配合有效分频表改为 1 后四次 G、75 条 DFS 命令 |
| bit 5 | `61 → 41`，当前观察项无变化，保留来源值 |
| bit 6 | `61 → 21`，CH1 消息宽度和 Rank 掩码均变零，容量 4096 → 2048 MiB。仍可能有个别访问 CH1 |
| bit 14、15 | 仅自动扫描路径。14 置位跳过 Rank/位宽探测，15 清零允许扫描成功后更新标志位 |
| `[18:16]` | 参与容量和地址映射。当前输入分别置其中任一位时得到 3072 MiB。匹配部分 6/12 GB 组的 3/4 处理。未证明三个位完全等效 |

### tpr6、tpr11、tpr12、tpr14

`tpr6=0x3514` 在 LP5 的 C PsLoop 中取 `[14:8]=0x35`。改成 `0x3414` 有 156 个 CSR 变化，`0x3515` 未见同样变化。LP4 的另一条件分支取低 7 位。推测与模拟接收初值有关，尚无匹配 PHY 手册将其确认为特定 Vref 或电压。`tpr11/12/14` 在当前路径未读，七组板级输入均为 0。

**需要继续验证的部分**包括 tpr0 的低位、tpr6 的物理意义、tpr10 最高位、tpr13 bit 5、不同板级映射、固件内部 SequenceCtrl 分派和训练后 MR 实值。单次差分无变化只能证明本次观察范围内无变化。
