# Packaging notes

The [source instructions](README.md#run-the-source) are enough to run and test the Python apps. The scripts here document how the 4.2.0 desktop packages were assembled. They depend on previous builds and a prepared toolchain.

- Windows uses Python 3.12, PyInstaller, the .NET Framework C# compiler and NSIS. The spec builds the app directory under `build/win/Coastal`. The prepare step of `pack_windows.py` reads the 4.0 portable archive from `../output`, the 4.1 ZIP from `../release17` and the NSIS license from the build directory. These paths are relative to the repository root. It checks the previous hashes before generating file lists.
- The removal helper combines `WindowsShared.cs`, `WindowsRemoval.cs` and the three versioned file lists. NSIS packages that helper as `Uninstall.exe`. The package step adds the uninstaller to the ZIP. The setup program combines `WindowsShared.cs` and `WindowsSetup.cs` with the ZIP embedded as the payload.
- `build_unix.py` reads both 4.1 archives from `../release17` to obtain the verified uv launchers, locked dependency lists and licenses. It adds the current source and writes a file receipt for each platform.
- `check_unix.py` exercises disposable installations under Linux. The Mac checks simulate the bundle layout. `windows/verify.py` checks the final archives against build outputs and the copy of `SHA256SUMS.txt` in the local release directory.

Previous releases, build directories and test environments are separate from the source tree.
