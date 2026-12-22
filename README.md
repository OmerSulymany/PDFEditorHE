# PDFEditorHE

עורך PDF מתקדם ל־Windows עם ממשק עברית ושפות נוספות.

PDFEditorHE is a multilingual Windows desktop PDF editor. View and annotate documents, rearrange pages, create QR codes, convert PDF to Word, compare versions, compress files, measure distances, extract images, and manage a searchable document library. Optional OneDrive and SharePoint connectivity requires the user's configuration and appropriate permissions.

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

Version 4.0.1 is a Store release candidate. Source is public; a Store-registered package identity, Windows installation/certification tests, and confirmation of third-party distribution obligations are pending. It has not yet been published on Microsoft Store.

## License

Project source: GNU AGPL-3.0-only. See [LICENSE](LICENSE). Third-party libraries and assets retain their applicable separate licenses. See the [notices](source/THIRD-PARTY-NOTICES.md).

Do not include personal documents, access tokens or organization credentials in public issue reports.

## Version 4.0.2

In the hand/view mode, click annotated internal PDF links (including exact destinations), web links and visible web/email addresses. A pointing-hand cursor identifies clickable areas. Dragging still pans or swipes; editing tools still edit. Local file launches, scripts and unsupported protocols are not executed.
