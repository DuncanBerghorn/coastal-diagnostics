# Coastal Diagnostics 4.2.0 release checks

The uninstall tests ran on disposable installations and fictional records. The existing personal installation and its records were excluded.

| Area | Coverage | Result |
| --- | --- | --- |
| Windows desktop | 54 tests including dialog state, cancellation, pending work, the handoff and existing app features | Passed |
| Windows native components | 21 checks of setup, removal, reinstall, locked data, changed files and previous 4.0 and 4.1 installation fixtures | Passed |
| Windows end to end | Qt exit through the NSIS uninstaller to the native helper, with test paths and automated result capture. Both history choices exercised | Passed |
| Windows packaged app | Self-test with all 15 readings available. The diagnostic test encodes this as exit code 20 | Passed |
| Unix code | 32 tests in Ubuntu on WSL | Passed |
| Linux x86-64 archive | Fresh runtime setup, 15 readings, full uninstall with each history choice, unrelated export preserved | Passed in Ubuntu on WSL |
| macOS arm64 archive | Bundle identifiers, Apple silicon binary header, launch permissions and both removal choices using Linux simulation | Passed in simulation. Native macOS launch, OS prompts and removal remain unverified |
| Release contents | Windows setup payload matched the ZIP. All 250 Windows files, 19 Linux files and 21 Mac files compared with expected hashes, with a separate receipt in each Unix bundle. Desktop entry points and removal code matched the build sources | Passed |
