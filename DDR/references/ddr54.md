# DDR54 reference locations / DDR54 参考定位

[Sources](README.md) · [资料索引](README.zh-CN.md) · [A733 DDRC](../analysis/bsp_boot0/ddrc_crosswalk.csv)

The comparison uses `DWC_ddrctl_ddr54 1.41a-lca02`, a DDR4/DDR5 instance whose shared CINIT contains conditional LPDDR paths. The paths and line numbers below help readers with access to that release locate the relevant definitions. Search by filename if your package layout differs. The A733 IP revision and synthesis options remain unknown. This repository does not include vendor source, register databases or RTL from the package.

原分析参考 DWC_ddrctl_ddr54 `1.41a-lca02`，生成实例支持 DDR4 / DDR5。共用 CINIT 保留 LPDDR 条件逻辑。下面的路径和行号可帮助有相应资料的读者定位。不同发行包的目录、行号可能不同，可以优先搜索文件名。A733 的 IP 修订号和综合选项仍未确认。这里没有收录该发行包的原厂源码、寄存器数据库或 RTL。

| Public evidence / 公开证据 | What to check / 如何使用 |
| --- | --- |
| [LP5 MMIO](../analysis/lp5_mmio.csv) · [83 offsets](../analysis/bsp_boot0/ddrc_crosswalk.csv) | Follow `mmio_seq` to the address, operation and call site. 用 `mmio_seq` 找回地址、操作和调用位置。 |
| [95 annotations](observed.csv) | The labels cover offsets seen across the baseline and DFS cases. The replay recomputes the accesses. 注释覆盖基线和 DFS 各例所见偏移的并集，回放时重新计算访问。 |
| [Feedback](../analysis/feedback.csv) · [DMEM](../docs/evidence/dmem.csv) | Compare writes after injecting synthetic feedback. The nine candidate fields in `trace.py` label the changes. 对照模拟反馈引起的写值变化，`trace.py` 标出九个候选位域。 |
| [PHY](../analysis/lp5_phy.csv) · [Calls](../analysis/lp5_calls.csv) | Track host writes by PHYInit phase, function and frequency state. 按 PHYInit 阶段、函数和频点追溯主机写入。 |

<a id="dwc-cinit-phyinit-setuserinput-lpddr54"></a>

### Mode register inputs / MR 组装

`02_CINIT/modules/physetup/src/dwc_cinit_phyinit_setuserinput_lpddr54.c`  ·  L187, L1058

The comment at line 1058 describes LPDDR4 1D training. Verify each bit against the actual firmware before applying those labels to LPDDR5.

第 1058 行的步骤注释涉及 LPDDR4 1D 训练。将这些标注用于 LPDDR5 之前，仍需用对应固件逐位核实。

<a id="addrmap"></a>

### Address mapping / 地址映射

`02_CINIT/modules/core/include/dwc_ddrctl_reg_map.h`  ·  L3247

[Bank and bank group examples](../docs/04-fex.md#basic) · [BA 和 BG 对照](../docs/zh-CN/04-fex.md#basic)

<a id="dwc-ddrctl-apb-adrdec"></a>

### APB decode / APB 地址译码

`01_RTL/apb/DWC_ddrctl_apb_adrdec.sv`  ·  L599

<a id="dwc-ddrctl-cinit-common-sequences"></a>

### DFI and refresh / DFI 与刷新

`02_CINIT/modules/sequences/src/dwc_ddrctl_cinit_common_sequences.c`  ·  L121

<a id="dwc-ddrctl-cinit-jedec-lpddr"></a>

### Latency selection / 延迟选择

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_jedec_lpddr.c`  ·  L516, L864

<a id="dwc-ddrctl-cinit-lpddr-sequences"></a>

### LPDDR sequencing and training hooks / LPDDR 初始化与训练后处理

`02_CINIT/modules/sequences/src/dwc_ddrctl_cinit_lpddr_sequences.c`  ·  L112, L242, L561, L582

<a id="dwc-ddrctl-cinit-pre-cfg"></a>

### Latency encoding / 延迟编码

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_pre_cfg.c`  ·  L1509, L2380, L2617

<a id="dwc-ddrctl-cinit-prgm-regb-ddrc"></a>

### Common registers / 公共寄存器

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_prgm_REGB_DDRC.c`  ·  L38

<a id="dwc-ddrctl-cinit-prgm-regb-freq"></a>

### Frequency banks / 分频点寄存器

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_prgm_REGB_FREQ.c`  ·  L2645

<a id="dwc-ddrphy-csr-all-cdefines"></a>

### PHY CSR comparison / PHY 寄存器对照

`05_PHY/software/ddr5/src/dwc_ddrphy_csr_ALL_cdefines.h`  ·  L1009, L18069

<a id="dwc-ddrphy-phyinit-g-execfw"></a>

### Firmware launch and mailbox / 固件执行和邮箱

`05_PHY/software/ddr5/src/dwc_ddrphy_phyinit_G_execFW.c`  ·  L46

<a id="dwc-ddrphy-phyinit-sequence"></a>

### Host sequence / 主机阶段调度

`05_PHY/software/ddr5/src/dwc_ddrphy_phyinit_sequence.c`  ·  L44

<a id="fields"></a>

### Generated fields / 实例位域

`00_Index/Fields.csv`

<a id="memorymapxml"></a>

### Generic register map and protocol variants / 通用寄存器与协议分支

`02_CINIT/library/scripts/MemoryMapXml.csv`  ·  L3806

<a id="readme"></a>

### Instance identification / 参考实例说明

`README.md`

<a id="registers"></a>

### Generated register names / 实例寄存器

`00_Index/Registers.csv`
