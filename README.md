# PDFEditorHE

עורך PDF מתקדם ל־Windows עם ממשק עברית ושפות נוספות.

PDFEditorHE is a multilingual Windows desktop PDF editor. View and annotate documents, rearrange pages, create QR codes, convert PDF to Word, compare versions, compress files, measure distances, extract images, and manage a searchable document library. Optional OneDrive and SharePoint connectivity requires the user's configuration and appropriate permissions.

## Download / הורדה

[**PDFEditorHE 4.1.1 for Windows (x64)**](https://github.com/OmerSulymany/PDFEditorHE/releases/tag/v4.1.1)

- [Standalone Windows installer (EXE)](https://github.com/OmerSulymany/PDFEditorHE/releases/download/v4.1.1/PDFEditorHE_4.1.1.0_x64_Setup.exe) — unsigned.
- [Microsoft Store submission package (MSIX)](https://github.com/OmerSulymany/PDFEditorHE/releases/download/v4.1.1/PDFEditorHE_4.1.1.0_x64.msix) — unsigned, intended for Store submission.
- [SHA-256 checksums](https://github.com/OmerSulymany/PDFEditorHE/releases/download/v4.1.1/SHA256SUMS.txt).

**עדכון מגרסה קודמת** — אם העדכון נתקע, שמרו את המסמכים, סגרו את כל חלונות PDFEditorHE והפעילו את קובץ ה־EXE שלמעלה מעל ההתקנה הקיימת. אין צורך להסיר את הגרסה הישנה. להתקנה מהחנות יש להשתמש בעדכוני Microsoft Store.

**Updating the standalone edition** — If the old updater stalls, save your documents, close all PDFEditorHE windows and run the EXE above over your existing installation. If a file remains in use, close the other window and choose Retry. Store installations use Microsoft Store updates.

## Signatures and booklet printing / חתימות והדפסת חוברות

[מדריך שימוש בעברית עם צילומי מסך · 4.1 guide and screenshots](GUIDE-4.1.md)

- פתחו מסמך ולחצו **Ctrl+Alt+S** ליצירה או להוספה של חתימה או חותמת שמורה.
- לחצו **Ctrl+P** ובחרו **חוברת** ו**כריכה מימין** להדפסת חוברת בעברית. בדקו את כיוון הדפים בעזרת **דף ניסיון לקיפול**.

Use **Ctrl+Alt+S** for visual signatures and stamps. Use **Ctrl+P** to print or export a booklet, select paper and margins, arrange multiple pages per sheet, choose a region, tile a poster, or print several PDFs. Direct PDF export preserves searchable source text where available, except when exporting a selected area. Visual signatures do not provide digital certification.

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

Version 4.1.1 is available on GitHub. The installer was tested on Windows with 4.1.0 open and again after closing it. The lock check prevented a partial upgrade and the in-place upgrade succeeded. Save cancellation and Windows launch refusal were tested with simulated prompts. Interactive Windows security prompts and physical printers have not been tested. Microsoft Store certification and publication are separate; this GitHub release has not been submitted to the Store.

## License

Project source: GNU AGPL-3.0-only. See [LICENSE](LICENSE). Third-party libraries and assets retain their applicable separate licenses. See the [notices](source/THIRD-PARTY-NOTICES.md).

Do not include personal documents, access tokens or organization credentials in public issue reports.

## Version 4.0.2

In the hand/view mode, click annotated internal PDF links (including exact destinations), web links and visible web/email addresses. A pointing-hand cursor identifies clickable areas. Dragging still pans or swipes; editing tools still edit. Local file launches, scripts and unsupported protocols are not executed.

## Version 4.0.3 — Check for updates

The toolbar and Help menu have a Check for updates action. The standalone Windows app checks this repository's latest stable GitHub release on demand and verifies the download length and GitHub SHA-256 digest before asking the user to launch the installer. The installer remains unsigned; Windows security prompts are not bypassed. The MSIX edition opens Microsoft Store instead. Install 4.0.3 once to enable the feature. Future releases must use a stable `vMAJOR.MINOR.PATCH` tag and the asset name `PDFEditorHE_MAJOR.MINOR.PATCH.0_x64_Setup.exe` with GitHub's SHA-256 digest.


## Version 4.0.4 — Print preview, donations and virtual printing

The updated source includes a physical bottom-right resize grip, print preview (Ctrl+P), printer and page setup, and a voluntary PayPal donation button. Printing from the preview renders PDF pages as images at bounded resolution; document links and other editor features are unchanged.

### Print from Word, a web browser, or another Windows application

1. In the standalone PDFEditorHE app, choose **File → Print from another application → Install PDFEditorHE printer** and approve the Windows administrator prompt. The application creates a queue using the existing Microsoft Print to PDF driver and PORTPROMPT: port; it does not install a new driver or change the default printer.
2. In the other application, press Ctrl+P and choose **PDFEditorHE**.
3. When Windows asks where to save, select the **PDFEditorHE Prints** folder under your Documents folder (the app shows its actual path).
4. Leave PDFEditorHE open with automatic intake enabled. The app opens complete new PDFs from this folder in separate windows. To use a different folder or while the app is closed, open the generated file manually.
5. To remove the optional printer, use **File → Print from another application → Remove PDFEditorHE printer** before uninstalling the application. The queue is optional and machine-wide, whereas the standalone app is installed per user.

The Microsoft Store edition uses the built-in **Microsoft Print to PDF** instead and can show a notification when a file is received in the designated folder. Actual virtual-printer registration and printing from other desktop applications need to be verified on Windows with the built-in driver available. Donations are optional and use a separate browser page; no features require payment.
