# PDFEditorHE

עורך PDF מתקדם ל־Windows עם ממשק עברית ושפות נוספות.

PDFEditorHE is a multilingual Windows desktop PDF editor. View and annotate documents, rearrange pages, create QR codes, convert PDF to Word, compare versions, compress files, measure distances, extract images, and manage a searchable document library. Optional OneDrive and SharePoint connectivity requires the user's configuration and appropriate permissions.

## Download / הורדה

[**PDFEditorHE 4.0.3 for Windows (x64)**](https://github.com/OmerSulymany/PDFEditorHE/releases/tag/v4.0.3)

- [Standalone Windows installer (EXE)](https://github.com/OmerSulymany/PDFEditorHE/releases/download/v4.0.3/PDFEditorHE_4.0.3.0_x64_Setup.exe) — unsigned.
- [Microsoft Store submission package (MSIX)](https://github.com/OmerSulymany/PDFEditorHE/releases/download/v4.0.3/PDFEditorHE_4.0.3.0_x64.msix) — unsigned, intended for Store submission.
- [SHA-256 checksums](https://github.com/OmerSulymany/PDFEditorHE/releases/download/v4.0.3/SHA256SUMS.txt).

## What is in this repository

- [Application source](source/) (Python / Qt).
- [Windows build information](source/BUILD-EMBEDDED.md) and PyInstaller build script.
- [Microsoft Store packaging script](scripts/Build-StorePackage.ps1) and [preparation instructions](README-STORE.md).
- [Draft store listing](listing/Store-Listing.md).
- [Privacy policy](docs/index.html).
- [Third-party notices and source information](source/THIRD-PARTY-NOTICES.md).

## Preview

![PDFEditorHE UI preview](previews/PDFEditorHE-editor-preview.png)

*This is an application preview from a test environment, not a screenshot of a certified Windows Store build.*

## Release status

Version 4.0.3 is available on GitHub. Windows runtime smoke tests and a standalone installer installation test passed. A live end-to-end upgrade on a user's PC has not been tested. Microsoft Store certification and publication are separate; this GitHub release has not been submitted to the Store.

## License

Project source: GNU AGPL-3.0-only. See [LICENSE](LICENSE). Third-party libraries and assets retain their applicable separate licenses. See the [notices](source/THIRD-PARTY-NOTICES.md).

Do not include personal documents, access tokens or organization credentials in public issue reports.

## Version 4.0.2

In the hand/view mode, click annotated internal PDF links (including exact destinations), web links and visible web/email addresses. A pointing-hand cursor identifies clickable areas. Dragging still pans or swipes; editing tools still edit. Local file launches, scripts and unsupported protocols are not executed.

## Version 4.0.3 — Check for updates

The toolbar and Help menu have a Check for updates action. The standalone Windows app checks this repository's latest stable GitHub release on demand and verifies the download length and GitHub SHA-256 digest before asking the user to launch the installer. The installer remains unsigned; Windows security prompts are not bypassed. The MSIX edition opens Microsoft Store instead. Install 4.0.3 once to enable the feature. Future releases must use a stable `vMAJOR.MINOR.PATCH` tag and the asset name `PDFEditorHE_MAJOR.MINOR.PATCH.0_x64_Setup.exe` with GitHub's SHA-256 digest.
