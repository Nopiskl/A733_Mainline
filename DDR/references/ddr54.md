# DDR54 参考定位 / DDR54 reference locations

[资料索引](README.zh-CN.md) · [Sources](README.md) · [A733 DDRC](../analysis/bsp_boot0/ddrc_crosswalk.csv)

原分析参考 DWC_ddrctl_ddr54 `1.41a-lca02`，生成实例支持 DDR4 / DDR5。共用 CINIT 保留 LPDDR 条件逻辑。下面的路径和行号仅帮助有相应授权资料的读者定位，不代表 A733 的 IP 配置或修订号。不同发行包的目录、行号可能不同，可优先搜索文件名。

The comparison used a DDR4/DDR5 instance with shared LPDDR code paths. Each entry identifies a file in the reference package by name and location. No vendor source, register database or RTL is distributed here. The IP revision and synthesis options used in A733 remain unknown.

| 公开证据 / Public evidence | 如何使用 / What to check |
| --- | --- |
| [LP5 MMIO](../analysis/lp5_mmio.csv) · [83 offsets](../analysis/bsp_boot0/ddrc_crosswalk.csv) | 通过 `mmio_seq` 找回原始访问。Follow `mmio_seq` to the observed address, operation and call site. |
| [95 annotations](observed.csv) | 所有基线与 DFS 的已见偏移并集。Labels are frozen annotations across multiple cases. The replay recomputes accesses. |
| [Feedback](../analysis/feedback.csv) · [DMEM](../docs/evidence/dmem.csv) | 观察合成反馈引起的写值变化。The nine candidate bit fields in `trace.py` label observed changes. |
| [PHY](../analysis/lp5_phy.csv) · [Calls](../analysis/lp5_calls.csv) | 按函数和频点追溯主机工作。Track host writes across PHYInit phases and frequency states. |

<a id="dwc-cinit-phyinit-setuserinput-lpddr54"></a>

### MR 组装 / Mode register inputs

`02_CINIT/modules/physetup/src/dwc_cinit_phyinit_setuserinput_lpddr54.c`  ·  L187, L1058

L1058 的步骤注释涉及 LPDDR4 1D。Verify each bit against the actual firmware before applying the labels to LPDDR5.

<a id="addrmap"></a>

### 地址映射 / Address mapping

`02_CINIT/modules/core/include/dwc_ddrctl_reg_map.h`  ·  L3247

[BA 和 BG 对照 / Bank and bank group examples](../docs/10-parameters.md#basic)

<a id="dwc-ddrctl-apb-adrdec"></a>

### APB 地址译码 / APB decode

`01_RTL/apb/DWC_ddrctl_apb_adrdec.sv`  ·  L599

<a id="dwc-ddrctl-cinit-common-sequences"></a>

### DFI 与刷新 / DFI and refresh

`02_CINIT/modules/sequences/src/dwc_ddrctl_cinit_common_sequences.c`  ·  L121

<a id="dwc-ddrctl-cinit-jedec-lpddr"></a>

### 延迟选择 / Latency selection

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_jedec_lpddr.c`  ·  L516, L864

<a id="dwc-ddrctl-cinit-lpddr-sequences"></a>

### LPDDR 初始化与训练后处理 / LPDDR sequencing and training hooks

`02_CINIT/modules/sequences/src/dwc_ddrctl_cinit_lpddr_sequences.c`  ·  L112, L242, L561, L582

<a id="dwc-ddrctl-cinit-pre-cfg"></a>

### 延迟编码 / Latency encoding

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_pre_cfg.c`  ·  L1509, L2380, L2617

<a id="dwc-ddrctl-cinit-prgm-regb-ddrc"></a>

### 公共寄存器 / Common registers

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_prgm_REGB_DDRC.c`  ·  L38

<a id="dwc-ddrctl-cinit-prgm-regb-freq"></a>

### 分频点寄存器 / Frequency banks

`02_CINIT/modules/core/src/dwc_ddrctl_cinit_prgm_REGB_FREQ.c`  ·  L2645

<a id="dwc-ddrphy-csr-all-cdefines"></a>

### PHY 寄存器对照 / PHY CSR comparison

`05_PHY/software/ddr5/src/dwc_ddrphy_csr_ALL_cdefines.h`  ·  L1009, L18069

<a id="dwc-ddrphy-phyinit-g-execfw"></a>

### 固件执行和邮箱 / Firmware launch and mailbox

`05_PHY/software/ddr5/src/dwc_ddrphy_phyinit_G_execFW.c`  ·  L46

<a id="dwc-ddrphy-phyinit-sequence"></a>

### 主机阶段调度 / Host sequence

`05_PHY/software/ddr5/src/dwc_ddrphy_phyinit_sequence.c`  ·  L44

<a id="fields"></a>

### 实例位域 / Generated fields

`00_Index/Fields.csv`

<a id="memorymapxml"></a>

### 通用寄存器与协议分支 / Generic register map and protocol variants

`02_CINIT/library/scripts/MemoryMapXml.csv`  ·  L3806

<a id="readme"></a>

### 参考实例说明 / Instance identification

`README.md`

<a id="registers"></a>

### 实例寄存器 / Generated register names

`00_Index/Registers.csv`
