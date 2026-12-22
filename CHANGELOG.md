# Coastal Diagnostics release history

## 4.2.0

- Open **Uninstall** in the desktop sidebar to review the app and data folders. The default keeps history. A separate confirmation allows permanent removal of shared scans, tickets, notes and local recovery copies.
- Windows setup registers an uninstaller for the current user. The portable ZIP includes the same removal tool. Previous supported Windows installations require separate confirmation.
- Linux and macOS use a list of installed files to check the current app and its private runtime. Unrelated documents, exported PDFs and unverified older runtimes are preserved.
- The Windows builds are unsigned. The Apple silicon preview remains unsigned and unnotarized, with physical Mac testing pending.

[4.2.0 downloads](https://github.com/DuncanBerghorn/coastal-diagnostics/releases/tag/v4.2.0) · [Checksums](SHA256SUMS.txt) · [Test details](qa/TEST-RESULTS.md)

## 4.1.0

First GitHub release. The source tree contains the Windows edition and the shared Linux and macOS edition. The downloadable builds include separate launchers.

- Windows adds startup analysis, drive and hardware details, and Windows event counts. The optional connection check separates DNS, HTTPS and ping results.
- The desktop editions share a 15-check workflow with ticket history, retests and PDF reports. Linux and macOS open system tools for manual repairs.
- Windows setup and portable builds are unsigned. The Apple silicon package is an unsigned preview. Linux requires x86-64, glibc 2.34 or later and Qt libraries. Linux and Mac first launch requires an internet connection.
- Automated checks cover 36 Windows tests and six each on Ubuntu and macOS. Physical Mac setup and live checks remain unverified.
- Review PDFs before sharing. Exported reports are unencrypted. Keep your previous history backed up before changing versions.

[4.1.0 checksums](https://github.com/DuncanBerghorn/coastal-diagnostics/releases/download/v4.1.0/SHA256SUMS.txt) · [Download and setup instructions](https://duncan.coastalritechhelp.com/#diagnostics)

## Earlier Windows builds

Earlier versions were distributed through the portfolio. Older databases may be unencrypted. This release does not retroactively protect those copies.
