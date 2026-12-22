# PDFEditorHE – Microsoft Store release preparation

This kit is a **release preparation bundle, not a final Store MSIX and not a completed publication**.

1. Reserve the app name in Partner Center using the MSIX route.
2. Copy the exact Package/Identity/Name, Package/Identity/Publisher and PublisherDisplayName values from Product identity.
3. On Windows x64, install the Windows SDK packaging tools and 7-Zip from their official sources.
4. From PowerShell run the included script, using the original verified EXE from the previous build:

```powershell
.\scripts\Build-StorePackage.ps1 -Installer "C:\Downloads\PDFEditorHE-4.0-x64-Setup.exe" -PackageName "<exact package name>" -Publisher "<exact publisher DN>" -PublisherDisplayName "<exact publisher display name>" -DisplayName "<reserved app name>"
```

5. Validate installation, startup and core workflows in a clean Windows 10/11 x64 environment; run the Windows App Certification Kit.
6. Publish the approved AGPL corresponding source (including build scripts, applicable upstream source and license obligations) and the privacy policy at stable HTTPS URLs, then fill the Store listing using the draft under listing/.
7. Upload the generated MSIX, complete declarations and age rating truthfully, and submit for Microsoft certification.

## Changes for release candidate 4.0.1
- Added Store packaging preparation with exact account identity parameters.
- Preserved original application functions and installer payload.
- Hardened the optional Microsoft Graph token cache using per-user Windows DPAPI. Old plaintext caches are discarded and require sign-in again. Actual Windows DPAPI integration remains to be tested.
- Added draft privacy notice, listing and license/source information, derived from the source code and original icon.
- Original v4.0 EXE is not replaced by this kit.

Do not distribute as an approved release until publisher identity, source rights, applicable third-party license obligations, privacy/support URLs and Windows certification readiness have been verified.

## GitHub Actions build
The repository's Windows build workflow performs a smoke test on source-related pushes. A manual run can build the account-specific unsigned MSIX using the exact Partner Center identity fields. It still needs Windows installation/certification validation before Store submission.
