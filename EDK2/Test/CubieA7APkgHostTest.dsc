## @file
#  Builds host-based unit tests for the Cubie A7A package.
#
#  These run on the development machine, not the board. The EDID parser is pure
#  logic, so it can be proven correct here before it ever runs on silicon --
#  which matters because every on-board iteration costs a reboot.
#
#  SPDX-License-Identifier: BSD-2-Clause-Patent
##

[Defines]
  PLATFORM_NAME           = CubieA7APkgHostTest
  PLATFORM_GUID           = 6F2A5D71-08C4-49B3-A1E6-95D7C0B2384F
  PLATFORM_VERSION        = 0.1
  DSC_SPECIFICATION       = 0x00010005
  OUTPUT_DIRECTORY        = Build/CubieA7A/HostTest
  SUPPORTED_ARCHITECTURES = IA32|X64
  BUILD_TARGETS           = NOOPT
  SKUID_IDENTIFIER        = DEFAULT

!include UnitTestFrameworkPkg/UnitTestFrameworkPkgHost.dsc.inc

[LibraryClasses]
  A733EdidLib|Library/A733EdidLib/A733EdidLib.inf

[Components]
  Test/A733EdidLib/A733EdidLibHostTest.inf
