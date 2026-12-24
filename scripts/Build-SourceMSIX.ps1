param(
    [string]$PackageName,
    [string]$Publisher,
    [string]$PublisherDisplayName,
    [string]$DisplayName = 'PDFEditorHE',
    [string]$Version = '4.1.1.0',
    [switch]$SmokeOnly
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$work = Join-Path $root 'build'
$payload = Join-Path $work 'payload'
$runtime = Join-Path $payload 'runtime'
$site = Join-Path $runtime 'Lib\site-packages'
$wheels = Join-Path $work 'wheels'
foreach ($p in @($work,$payload,$runtime,$site,$wheels)) {
    New-Item -ItemType Directory -Force -Path $p | Out-Null
}
$pythonZip = Join-Path $work 'python-3.12.8-embed-amd64.zip'
Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip' -OutFile $pythonZip
Expand-Archive -Path $pythonZip -DestinationPath $runtime -Force
python -m pip download --disable-pip-version-check --only-binary=:all: -r (Join-Path $root 'source\requirements-lock-win-x64.txt') --dest $wheels
if ($LASTEXITCODE -ne 0) { throw 'Wheel download failed.' }
$extract = @'
import sys, zipfile, shutil
from pathlib import Path
src, dest = map(Path, sys.argv[1:])
for wheel in src.glob("*.whl"):
    with zipfile.ZipFile(wheel) as z:
        z.extractall(dest)
for folder in dest.glob("*.data"):
    if folder.is_dir():
        shutil.rmtree(folder)
# The unpacked python-docx development template contains OPC-reserved file
# names ([Content_Types].xml and .rels). Runtime uses default.docx instead.
shutil.rmtree(dest / "docx" / "templates" / "default-docx-template", ignore_errors=True)
# NumPy's optional f2py development tests include dot-prefixed fixture names.
shutil.rmtree(dest / "numpy" / "f2py" / "tests", ignore_errors=True)
# Keep the compressed default document, all runtime binaries, and licenses.
assert (dest / "docx" / "templates" / "default.docx").is_file()
'@
python -c $extract $wheels $site
if ($LASTEXITCODE -ne 0) { throw 'Wheel extraction failed.' }
[IO.File]::WriteAllText((Join-Path $runtime 'python312._pth'), "python312.zip`r`n.`r`n..`r`nLib/site-packages`r`nimport site`r`n", [Text.Encoding]::ASCII)
Copy-Item (Join-Path $site 'pywin32_system32\*.dll') $runtime -Force
Copy-Item (Join-Path $site 'PySide6\msvcp140*.dll') $runtime -Force
foreach ($f in @('concrt140.dll','vccorlib140.dll')) {
    $path = Join-Path $site "PySide6\$f"
    if (Test-Path $path) { Copy-Item $path $runtime -Force }
}
Copy-Item (Join-Path $root 'source\*.py') $payload -Force
Copy-Item (Join-Path $root 'source\icon.ico') $payload -Force
Copy-Item (Join-Path $root 'source\LICENSE*') $payload -Force
Copy-Item (Join-Path $root 'source\THIRD-PARTY-NOTICES.md') $payload -Force
Copy-Item (Join-Path $root 'source\requirements-lock-win-x64.txt') $payload -Force
Copy-Item (Join-Path $root 'listing\Privacy-Policy.html') $payload -Force
# Use separate, synthetic app data for CI smoke tests; no real account.
$oldAppData = $env:APPDATA
$oldQpa = $env:QT_QPA_PLATFORM
$env:APPDATA = Join-Path $work 'test-appdata'
$env:QT_QPA_PLATFORM = 'offscreen'
try {
    & (Join-Path $runtime 'python.exe') (Join-Path $root 'scripts\SmokeTest.py')
    if ($LASTEXITCODE -ne 0) { throw 'Windows embedded runtime smoke test failed.' }
    & (Join-Path $runtime 'python.exe') (Join-Path $root 'scripts\UpdateExitTest.py')
    if ($LASTEXITCODE -ne 0) { throw 'Update exit tests failed.' }
} finally {
    $env:APPDATA = $oldAppData
    $env:QT_QPA_PLATFORM = $oldQpa
}
if ($SmokeOnly) { Write-Host 'Smoke-only run complete; no Store package created.'; exit 0 }
if ([string]::IsNullOrWhiteSpace($PackageName) -or [string]::IsNullOrWhiteSpace($Publisher) -or [string]::IsNullOrWhiteSpace($PublisherDisplayName)) { throw 'Exact Partner Center package identity fields are required.' }
if ($PackageName -notmatch '^[A-Za-z0-9][A-Za-z0-9.-]{2,49}$' -or $Version -notmatch '^\d+\.\d+\.\d+\.0$') { throw 'Invalid Store identity or version.' }
$nsis = (Get-Command makensis.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $nsis) { $nsis = "${env:ProgramFiles(x86)}\NSIS\makensis.exe" }
if (-not (Test-Path $nsis)) {
    choco install nsis -y --no-progress
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $nsis)) { throw 'NSIS is required to compile the launcher.' }
}
Copy-Item (Join-Path $root 'source\Launcher.nsi') $payload -Force
Push-Location $payload
try {
    & $nsis 'Launcher.nsi'
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path 'PDFEditorHE.exe')) { throw 'Launcher build failed.' }
} finally { Pop-Location }
Remove-Item (Join-Path $payload 'Launcher.nsi')
# Build a standalone per-user setup for testing outside Microsoft Store.
$out = Join-Path $root 'dist'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$setup = Join-Path $out "PDFEditorHE_${Version}_x64_Setup.exe"
Push-Location (Join-Path $root 'source')
try {
    & $nsis "/DPAYLOAD=$payload" "/DOUTPUT=$setup" "/DVERSION=$Version" 'Installer.nsi'
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $setup)) { throw 'Standalone installer build failed.' }
} finally { Pop-Location }
Get-FileHash -Path $setup -Algorithm SHA256
$assets = Join-Path $payload 'Assets'
New-Item -ItemType Directory -Path $assets -Force | Out-Null
Copy-Item (Join-Path $root 'assets\*.png') $assets -Force
function Escape-Xml([string]$value) { [Security.SecurityElement]::Escape($value) }
$n=Escape-Xml $PackageName; $p=Escape-Xml $Publisher; $pd=Escape-Xml $PublisherDisplayName; $dn=Escape-Xml $DisplayName; $v=Escape-Xml $Version
$manifest = @"
<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10" xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities" IgnorableNamespaces="uap rescap">
  <Identity Name="$n" Publisher="$p" Version="$v" ProcessorArchitecture="x64" />
  <Properties><DisplayName>$dn</DisplayName><PublisherDisplayName>$pd</PublisherDisplayName><Logo>Assets\StoreLogo.png</Logo></Properties>
  <Dependencies><TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.19041.0" /></Dependencies>
  <Resources><Resource Language="he-IL" /><Resource Language="en-US" /></Resources>
  <Applications><Application Id="PDFEditorHE" Executable="PDFEditorHE.exe" EntryPoint="Windows.FullTrustApplication">
    <uap:VisualElements DisplayName="$dn" Description="PDF editor and document tools" BackgroundColor="transparent" Square150x150Logo="Assets\Square150x150Logo.png" Square44x44Logo="Assets\Square44x44Logo.png">
      <uap:DefaultTile Wide310x150Logo="Assets\Wide310x150Logo.png" Square310x310Logo="Assets\Square310x310Logo.png" />
    </uap:VisualElements>
  </Application></Applications>
  <Capabilities><Capability Name="internetClient"/><rescap:Capability Name="runFullTrust"/></Capabilities>
</Package>
"@
[IO.File]::WriteAllText((Join-Path $payload 'AppxManifest.xml'),$manifest,[Text.UTF8Encoding]::new($false))
$sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
$makeAppx = Get-ChildItem $sdk -Filter MakeAppx.exe -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.Directory.Name -eq 'x64' } | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeAppx) { throw 'Windows SDK MakeAppx.exe was not found.' }
$out = Join-Path $root 'dist'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$msix = Join-Path $out "PDFEditorHE_${Version}_x64.msix"
& $makeAppx.FullName pack /d $payload /p $msix /o /v
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $msix)) { throw 'MSIX package failed.' }
Get-FileHash -Path $msix -Algorithm SHA256
Write-Host 'Built unsigned MSIX for Store submission; Windows installation and certification validation still required.'
