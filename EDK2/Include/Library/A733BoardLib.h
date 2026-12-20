/** @file
  Radxa Cubie A7A pin and power assignments are defined in Library/CubieA7ABoardLib.
    - No voltages here. Drivers only ever flip single, already-verified switches.
    - Each entry is checked line by line against that board's live pin/PMIC dump
      before it is set Present; unknown = A733_PIN_NONE / FALSE.

  Copyright (c) 2026, by-ai-for-ai contributors.
  SPDX-License-Identifier: BSD-2-Clause-Patent
**/

#ifndef A733_BOARD_LIB_H_
#define A733_BOARD_LIB_H_

#include <Library/A733GpioLib.h>

typedef struct {
  CONST CHAR8  *Name;           ///< "Radxa Cubie A7A"
  CONST CHAR8  *Vendor;         ///< "Radxa"
  CONST CHAR8  *Manufacturer;   ///< SMBIOS Type 1/2 manufacturer, "Radxa"
  CONST CHAR8  *Compatible;     ///< DT compatible, for logs/assertions only (never to select a board)

  // PCIe slot / FPC (SunxiPcieDxe). Level = the level that means "on"/"asserted".
  A733_PIN     PciePower;       ///< slot power enable
  A733_PIN     PciePerst;       ///< PERST#: Level = asserted level; released by driving !Level
  A733_PIN     PcieWake;        ///< WAKE#: driven to Level as an output

  // USB (SunxiUsbDxe)
  A733_PIN     UsbVbus1;        ///< VBUS enable for EHCI1/OHCI1 (Cubie A7A usb1-vbus PM5)
  A733_PIN     UsbVbus0;        ///< second host VBUS switch (Cubie A7A usb0-vbus PL2). Never a dual-role USB-C
                                ///< port: there VBUS belongs to the Type-C controller

  // PMIC (SunxiPmicDxe): only single switches, never voltages.
  BOOLEAN      EnableDc1Sw1;    ///< DC1SW1 feeds the Ethernet PHY 3.3 V on boards with Ethernet

  // Capabilities
  BOOLEAN      HasSpiNor;
  BOOLEAN      HasEthernet;

  // Ethernet (SunxiGmacPlatformDxe). Only read when HasEthernet is TRUE.
  UINT32       GmacGlue;        ///< GMAC0 glue register (0x04508000) value Linux programs on this board, read live.
                                ///< Bits 1:0 = transmit clock (1 = from the PHY, aw,rgmii-clk-ext; 2 = internal),
                                ///< bit 2 = RGMII. 0 = not measured yet: the driver then does not register.
  A733_PIN     GmacPhyReset;    ///< PHY reset line, Level = asserted level. NONE = the board has no PHY reset pin.

  // Keep the upstream board descriptor layout. These SDIO fields are unused on the Cubie A7A.
  BOOLEAN      HasWifiAic8800;  ///< an AIC8800D80 on SMHC1 (SDIO on PG0-PG5, function 2)
  A733_PIN     WifiReset;       ///< the chip's reset/enable line, Level = asserted (reset) level

  // A Wi-Fi module on USB (SunxiUsbDxe switches it on so it enumerates like any other USB device).
  // Level = the level that means "on". NONE on boards without one.
  A733_PIN     UsbWifiPower;    ///< the module's supply switch (Cubie A7A PM0: 3.3 V to the FCU760K)
  A733_PIN     UsbWifiEnable;   ///< the module's chip-enable (Cubie A7A PM1), driven after the supply
} A733_BOARD_DESC;

/**
  @return This board's description. Never NULL.
**/
CONST A733_BOARD_DESC *
EFIAPI
A733GetBoardDesc (
  VOID
  );

#endif
