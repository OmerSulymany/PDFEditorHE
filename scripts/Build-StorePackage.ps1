param(
    [Parameter(Mandatory=$true)][string]$Installer,
    [Parameter(Mandatory=$true)][string]$PackageName,
    [Parameter(Mandatory=$true)][string]$Publisher,
    [Parameter(Mandatory=$true)][string]$PublisherDisplayName,
    [string]$DisplayName = "PDFEditorHE",
    [string]$Version = "4.0.1.0",
    [string]$Output = "$PWD\PDFEditorHE_4.0.1.0_x64.msix"
)
$ErrorActionPreference = 'Stop'
if ($PackageName -notmatch '^[A-Za-z0-9][A-Za-z0-9.-]{2,49}$') { throw 'Use the exact package identity name from Partner Center.' }
if ($Version -notmatch '^\d+\.\d+\.\d+\.0$') { throw 'Store package versions must have four parts and end in zero.' }
if ([string]::IsNullOrWhiteSpace($Publisher) -or [string]::IsNullOrWhiteSpace($PublisherDisplayName)) { throw 'Use the exact Publisher and PublisherDisplayName from Partner Center.' }
$root = Split-Path $PSScriptRoot -Parent
$installerPath = (Resolve-Path $Installer).Path
$expectedHash = '267e547b1c2b056b224ad4f93d5d6c034a1926a558a2128de3c7428edd82ad23'
if ((Get-FileHash $installerPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) {
    throw 'Installer hash differs from the verified v4.0 package. Do not substitute a different file.'
}
$seven = (Get-Command 7z.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $seven) { $seven = "$env:ProgramFiles\7-Zip\7z.exe" }
if (-not (Test-Path $seven)) { throw "Install 7-Zip from https://www.7-zip.org/ before packaging." }
$sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
$makeAppx = Get-ChildItem $sdk -Filter MakeAppx.exe -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.Directory.Name -eq 'x64' } | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeAppx) { throw 'Install the Windows SDK packaging tools (MakeAppx.exe).' }
$tmp = Join-Path $env:TEMP ("PDFEditorHE-MSIX-" + [guid]::NewGuid().ToString("N"))
$payload = Join-Path $tmp 'payload'
New-Item -ItemType Directory -Path $tmp | Out-Null
New-Item -ItemType Directory -Path $payload | Out-Null
try {
    & $seven x "-o$payload" -y $installerPath | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Installer extraction failed.' }
    $pluginDir = Join-Path $payload '$PLUGINSDIR'
    if (Test-Path -LiteralPath $pluginDir) { Remove-Item -LiteralPath $pluginDir -Recurse -Force }
    Get-ChildItem $payload -File | Where-Object { $_.Name -match '^uninstall\.exe$' } | Remove-Item -Force
    if (-not (Test-Path (Join-Path $payload 'PDFEditorHE.exe'))) { throw 'Application launcher missing.' }
    if (-not (Test-Path (Join-Path $payload 'runtime\pythonw.exe'))) { throw 'Embedded runtime missing.' }
    Copy-Item (Join-Path $root 'source\*.py') $payload -Force
    Copy-Item (Join-Path $root 'source\LICENSE*') $payload -Force
    Copy-Item (Join-Path $root 'source\THIRD-PARTY-NOTICES.md') $payload -Force
    Copy-Item (Join-Path $root 'source\requirements-lock-win-x64.txt') $payload -Force
    Copy-Item (Join-Path $root 'listing\Privacy-Policy.html') $payload -Force
    $assets = Join-Path $payload 'Assets'
    New-Item -ItemType Directory -Path $assets | Out-Null
    Copy-Item (Join-Path $root 'assets\*.png') $assets -Force
    function Escape-Xml([string]$value) { [Security.SecurityElement]::Escape($value) }
    $n = Escape-Xml $PackageName
    $p = Escape-Xml $Publisher
    $pd = Escape-Xml $PublisherDisplayName
    $dn = Escape-Xml $DisplayName
    $v = Escape-Xml $Version
    $manifest = @"
<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10" xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities" IgnorableNamespaces="uap rescap">
  <Identity Name="$n" Publisher="$p" Version="$v" ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>$dn</DisplayName>
    <PublisherDisplayName>$pd</PublisherDisplayName>
    <Logo>Assets\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.19041.0" />
  </Dependencies>
  <Resources>
    <Resource Language="he-IL" />
    <Resource Language="en-US" />
  </Resources>
  <Applications>
    <Application Id="PDFEditorHE" Executable="PDFEditorHE.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="$dn" Description="PDF editor and document tools" BackgroundColor="transparent" Square150x150Logo="Assets\Square150x150Logo.png" Square44x44Logo="Assets\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\Wide310x150Logo.png" Square310x310Logo="Assets\Square310x310Logo.png" />
      </uap:VisualElements>
    </Application>
  </Applications>
  <Capabilities>
    <Capability Name="internetClient" />
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"@
    [IO.File]::WriteAllText((Join-Path $payload 'AppxManifest.xml'), $manifest, [Text.UTF8Encoding]::new($false))
    & $makeAppx.FullName pack /d $payload /p $Output /o
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Output)) { throw 'MSIX package creation failed.' }
    Get-FileHash $Output -Algorithm SHA256
    Write-Host 'MSIX built. Validate on Windows with the Windows App Certification Kit. Submit via Partner Center; do not self-sign a Store submission with an unrelated certificate.'
} finally {
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
}
