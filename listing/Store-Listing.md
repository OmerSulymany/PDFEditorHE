# Microsoft Store listing — PDFEditorHE (draft)

## Hebrew (he-IL)
**App name:** PDFEditorHE – עורך PDF

**Short description:** עורך PDF בעברית: קריאה, עריכה, המרה ל־Word, דחיסה, QR, השוואת מסמכים וכלים מקצועיים.

**Description:**
PDFEditorHE הוא יישום שולחן עבודה המשלב כלי עבודה מתקדמים למסמכי PDF בממשק נקי ונוח בעברית ובשפות נוספות. פתח מסמכים מקומיים, הוסף סימונים וטקסט, ארגן עמודים, המר מסמכים ל־Word, צור קודי QR והשווה גרסאות — מתוך יישום אחד.

- פתיחה, ניווט, עריכה, סימניות וסידור עמודים.
- המרת PDF ל־Word, בכפוף למבנה המסמך.
- יצירת QR והטמעה במסמך.
- דחיסה, מדידת מרחקים ושטחים, חילוץ תמונות וקישורים.
- השוואת גרסאות, זיהוי עמודים כפולים ותיקון PDF פגום.
- יצירת תוכן עניינים מקושר וספריית מסמכים מקומית עם חיפוש.
- סריקה באמצעות סורק תואם Windows WIA.
- חיבור אופציונלי לשירותי ענן, בכפוף להגדרות ולהרשאות.

רוב הפעולות מתבצעות במחשב שלך, ללא העלאה לשרת עיבוד של המפתח.

## English (en-US)
**App name:** PDFEditorHE – PDF Editor

**Short description:** A multilingual PDF editor with Word conversion, QR codes, compression, comparison, and document organization.

**Description:**
PDFEditorHE brings advanced PDF tools together in a clean multilingual desktop interface, including Hebrew. Open local documents, add text and annotations, organize pages, convert to Word, create QR codes, compare revisions, and organize your document library.

- PDF viewing, navigation, editing, bookmarks and page organization.
- PDF-to-Word conversion; fidelity varies with the document layout.
- QR creation and embedding.
- Compression, distance and area measurements, and image/link extraction.
- Document comparison, duplicate page detection and PDF repair.
- Linked table of contents and searchable local document library.
- Scanning with a compatible Windows WIA scanner.
- Optional cloud connectivity, subject to setup and permissions.

Most features run locally without sending documents to a developer-operated processing server.

## Proposed Store configuration
- Price: Free (owner confirmed preference; no in-app purchases proposed).
- Category: Productivity.
- Architecture: x64.
- Devices: Windows desktop.
- Version: 4.0.1.0 (release candidate; DPAPI cloud-cache hardening).
- Restricted capability: runFullTrust — required to execute the desktop Qt application, read/write user-selected documents, and communicate with optional WIA scanners and cloud services.
- Account requirement: None for local tools; Microsoft organizational account and configuration for Graph integrations.
- Internet: Optional for cloud or URL download.
- Certification notes: basic local functions can be tested without credentials. Use a non-sensitive PDF and, optionally, a WIA-compatible scanner. Cloud integration requires a separately configured organizational tenant and permissions; do not provide real credentials in certification notes.
- Privacy policy URL: publish the supplied Privacy-Policy.html on a stable public HTTPS page before submission.
- Support contact: publisher to supply a verified email or support URL.
- Store product identity and final reserved app name: supplied by owner's Partner Center.
- Final certification and Windows installation tests: outstanding.
