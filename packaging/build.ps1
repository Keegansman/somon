param(
    [ValidateSet('ThirdPartyRelease', 'LocalPersonal', 'LocalPersonalStableCandidate', 'LocalPersonalStable', 'LocalUpdate')]
    [string]$BuildType = 'ThirdPartyRelease',
    [string]$SdkDirectory = (Join-Path $PSScriptRoot '../build/tools/webview2-sdk'),
    [string]$Iscc = (Join-Path $PSScriptRoot '../build/tools/inno/ISCC.exe'),
    [string]$WebViewBootstrapper = (Join-Path $PSScriptRoot '../build/tools/MicrosoftEdgeWebview2Setup.exe'),
    [string]$StageDirectory = '',
    [string]$OutputDirectory = ''
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
if ($BuildType -eq 'ThirdPartyRelease') {
    & (Join-Path $PSScriptRoot 'Check-ReleasePolicy.ps1') -PolicyPath (Join-Path $PSScriptRoot 'RELEASE_POLICY.json')
} elseif ($BuildType -eq 'LocalUpdate') {
    Write-Warning 'Atualização local para a instalação principal. Uso pessoal; não redistribuir a terceiros.'
} elseif ($BuildType -eq 'LocalPersonal') {
    Write-Warning 'Build pessoal de validação: não redistribuir a terceiros; o gate de release permanece ativo.'
}
$rcVersion = '0.22.0 RC1'
$stableVersion = '1.2.0'
$isRcBuild = $BuildType -eq 'LocalPersonal'
$version = if ($isRcBuild) { $rcVersion } else { $stableVersion }
$versionSlug = if ($isRcBuild) { '0.22.0-RC1' } else { $stableVersion }
$hostFileVersion = if ($isRcBuild) { '0.22.0.1' } else { "$stableVersion.0" }
if ($BuildType -eq 'LocalPersonal' -and $version -notmatch '\bRC[0-9]+\b') {
    throw 'O canal LocalPersonal aceita somente versões candidatas RC.'
}
if ($BuildType -ne 'LocalPersonal' -and $version -match '\bRC[0-9]+\b') {
    throw 'Versões RC só podem ser compiladas no canal LocalPersonal.'
}
if (-not $StageDirectory) {
    $stageName = switch ($BuildType) {
        'LocalPersonal' { 'stage-0.22.0-rc1-personal' }
        'LocalPersonalStableCandidate' { 'stage-0.22.0-stable-personal-candidate' }
        'LocalPersonalStable' { 'stage-0.22.0-stable-personal' }
        default { "stage-$stableVersion" }
    }
    $StageDirectory = Join-Path $PSScriptRoot "../build/$stageName"
}
if (-not $OutputDirectory) {
    $OutputDirectory = switch ($BuildType) {
        'LocalPersonal' { Join-Path $PSScriptRoot '../dist/local-personal' }
        'LocalPersonalStableCandidate' { Join-Path $PSScriptRoot '../dist/local-personal-stable-candidate' }
        'LocalPersonalStable' { Join-Path $PSScriptRoot '../dist/local-personal-stable' }
        default { Join-Path $PSScriptRoot '../dist' }
    }
}
$stage = [IO.Path]::GetFullPath($StageDirectory)
$output = [IO.Path]::GetFullPath($OutputDirectory)

# OneDrive cloud placeholders are not path redirects. Permit only those tags;
# reject symlinks, junctions and every other reparse tag, including ancestors.
if (-not ('SetupCoachPackagingPath' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class SetupCoachPackagingPath {
    [StructLayout(LayoutKind.Sequential)] struct TagInfo { public uint Attributes; public uint Tag; }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern SafeFileHandle CreateFile(string path, uint access, uint share, IntPtr security,
                                           uint creation, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool GetFileInformationByHandleEx(SafeFileHandle file, int kind,
                                                    out TagInfo info, uint size);
    public static bool IsCloudPlaceholder(string path) {
        using (var file = CreateFile(path, 0, 7, IntPtr.Zero, 3, 0x02200000, IntPtr.Zero)) {
            if (file.IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error());
            TagInfo info;
            if (!GetFileInformationByHandleEx(file, 9, out info, 8))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            return (info.Tag & 0xFFFF0FFFu) == 0x9000001Au;
        }
    }
}
'@
}

function Assert-SafePath([string]$Path) {
    $current = [IO.Path]::GetFullPath($Path)
    while ($current) {
        if (Test-Path -LiteralPath $current) {
            $item = Get-Item -LiteralPath $current -Force
            if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
                -not [SetupCoachPackagingPath]::IsCloudPlaceholder($current)) {
                throw "Link ou redirecionamento recusado: $current"
            }
        }
        $parent = [IO.Path]::GetDirectoryName($current)
        if ($parent -eq $current) { break }
        $current = $parent
    }
}

function Copy-PackageFile([string]$Source, [string]$Destination) {
    Assert-SafePath $Source
    Assert-SafePath $Destination
    if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) {
        throw "Arquivo obrigatorio ausente: $Source"
    }
    New-Item -ItemType Directory -Path (Split-Path $Destination -Parent) -Force | Out-Null
    Copy-Item -LiteralPath $Source -Destination $Destination
}

foreach ($path in @($root, $stage, $output, $SdkDirectory, $Iscc, $WebViewBootstrapper)) {
    Assert-SafePath $path
}
if (Test-Path -LiteralPath $stage) {
    throw 'O estagio ja existe. Escolha outro -StageDirectory; nenhum arquivo foi apagado.'
}
$serverSource = [IO.File]::ReadAllText((Join-Path $root 'server.py'))
if ($serverSource -notmatch ('(?m)^VERSION\s*=\s*[''"]' + [regex]::Escape($version) + '[''"]')) {
    throw 'A versao do servidor diverge do pacote. Revise a versao antes de compilar.'
}
$hostSource = Join-Path $root 'desktop/CoachWindow.cs'
$hostText = [IO.File]::ReadAllText($hostSource)
if ($hostText -notmatch ('AssemblyFileVersion\("' + [regex]::Escape($hostFileVersion) + '"\)') -or
    $hostText -notmatch ('AssemblyInformationalVersion\("' + [regex]::Escape($version) + '"\)')) {
    throw 'A versao do host desktop diverge do pacote. Revise as versoes antes de compilar.'
}
$core = Join-Path $SdkDirectory 'lib/net462/Microsoft.Web.WebView2.Core.dll'
$forms = Join-Path $SdkDirectory 'lib/net462/Microsoft.Web.WebView2.WinForms.dll'
$loader = Join-Path $SdkDirectory 'runtimes/win-x64/native/WebView2Loader.dll'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
foreach ($file in @($core, $forms, $loader, $compiler, $Iscc, $WebViewBootstrapper)) {
    Assert-SafePath $file
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Ferramenta ausente: $file" }
}
$bootstrapSignature = Get-AuthenticodeSignature -LiteralPath $WebViewBootstrapper
if ($bootstrapSignature.Status -ne 'Valid' -or
    $bootstrapSignature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation(?:,|$)') {
    throw 'O bootstrapper WebView2 precisa ter assinatura Microsoft valida.'
}
$packagePython = Join-Path $root 'runtime/python.exe'
Assert-SafePath $packagePython
Push-Location -LiteralPath $root
try {
    $productionFiles = @(& $packagePython -B -c 'from packaging.build_portable import production_files; print(*production_files(), sep=chr(10))')
    if ($LASTEXITCODE -ne 0 -or -not $productionFiles.Count) { throw 'Falha ao validar a lista de arquivos de produção.' }
} finally { Pop-Location }

$desktop = Join-Path $stage 'desktop'
$hostOutput = Join-Path $desktop 'SetupCoach.exe'
New-Item -ItemType Directory -Path $desktop -Force | Out-Null
$icon = Join-Path $root 'web/icon.ico'
Assert-SafePath $hostSource
Assert-SafePath $icon
& $compiler /nologo /target:winexe /platform:x64 "/out:$hostOutput" "/win32icon:$icon" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Net.Http.dll "/reference:$core" "/reference:$forms" $hostSource
if ($LASTEXITCODE -ne 0) { throw 'Falha na compilacao da janela.' }
foreach ($file in @($core, $forms, $loader)) {
    Copy-PackageFile $file (Join-Path $desktop (Split-Path $file -Leaf))
}

# Both package formats use the same AST-checked production inventory.
# Keep the explicit runtime list here for production_files().
$runtimeFiles = @('_asyncio.pyd','_bz2.pyd','_ctypes.pyd','_decimal.pyd','_elementtree.pyd',
    '_hashlib.pyd','_lzma.pyd','_multiprocessing.pyd','_overlapped.pyd','_queue.pyd',
    '_remote_debugging.pyd','_socket.pyd','_sqlite3.pyd','_ssl.pyd','_uuid.pyd','_wmi.pyd',
    '_zoneinfo.pyd','_zstd.pyd','libcrypto-3.dll','libffi-8.dll','libssl-3.dll','libtommath.dll',
    'LICENSE.txt','pyexpat.pyd','python.cat','python.exe','python3.dll','python314._pth',
    'python314.dll','python314.zip','pythonw.exe','select.pyd','sqlite3.dll','unicodedata.pyd',
    'vcruntime140_1.dll','vcruntime140.dll','winsound.pyd')
foreach ($name in $productionFiles) {
    if ($name.StartsWith('desktop/')) { continue } # Native libraries and licenses come from the SDK.
    Copy-PackageFile (Join-Path $root $name) (Join-Path $stage $name)
}
$requiredPayload = @('desktop/SetupCoach.exe','desktop/Microsoft.Web.WebView2.Core.dll',
    'desktop/Microsoft.Web.WebView2.WinForms.dll','desktop/WebView2Loader.dll',
    'history_store.py','coach.py','web/champion-profiles.json','runtime/python.exe','runtime/pythonw.exe','runtime/_sqlite3.pyd',
    'runtime/sqlite3.dll','web/index.html','web/app.js','certs/riotgames.pem','CHANGELOG.md')
foreach ($relative in $requiredPayload) {
    if (-not (Test-Path -LiteralPath (Join-Path $stage $relative) -PathType Leaf)) {
        throw "Recurso obrigatório ausente no pacote: $relative"
    }
}
$licenses = @(Get-ChildItem -LiteralPath $SdkDirectory -File -Force |
    Where-Object { $_.Name -match '^(LICENSE|NOTICE)(\.[A-Za-z]+)?$' })
if (-not ($licenses | Where-Object { $_.Name -match '^LICENSE' })) {
    throw 'Licenca WebView2 ausente no SDK.'
}
foreach ($license in $licenses) {
    Copy-PackageFile $license.FullName (Join-Path $desktop "licenses/$($license.Name)")
}

if ($BuildType -eq 'LocalUpdate') {
    [IO.File]::WriteAllText((Join-Path $stage 'BUILD_CHANNEL.txt'),
        "CANAL: ATUALIZAÇÃO LOCAL`r`nUso pessoal; não redistribuir a terceiros.`r`nGate de distribuição SC-07 permanece ativo.`r`n",
        (New-Object Text.UTF8Encoding($false)))
} elseif ($BuildType -eq 'LocalPersonal') {
    [IO.File]::WriteAllText((Join-Path $stage 'BUILD_CHANNEL.txt'),
        "CANAL: RC1 PESSOAL`r`nUso para validação local. Não redistribuir a terceiros.`r`nGate de distribuição Riot/SC-07 continua bloqueado.`r`n",
        (New-Object Text.UTF8Encoding($false)))
} elseif ($BuildType -in @('LocalPersonalStableCandidate', 'LocalPersonalStable')) {
    $stableMarker = if ($BuildType -eq 'LocalPersonalStableCandidate') {
        "CANAL: ESTAVEL PESSOAL CANDIDATA`r`nValidacao pessoal isolada; não redistribuir a terceiros.`r`n"
    } else {
        "CANAL: ESTAVEL PESSOAL`r`nUso pessoal; não redistribuir a terceiros.`r`n"
    }
    $stableMarker += "Gate de distribuição Riot/SC-07 continua bloqueado.`r`n"
    [IO.File]::WriteAllText((Join-Path $stage 'BUILD_CHANNEL.txt'), $stableMarker,
        (New-Object Text.UTF8Encoding($false)))
}

$manifest = Join-Path $stage 'MANIFEST_SHA256.txt'
Push-Location -LiteralPath $root
try {
    $hashes = @(& $packagePython -B -c 'import sys; from packaging.build_portable import audit_folder; print(*(digest + chr(32)*2 + path for path, digest in audit_folder(sys.argv[1]).items()), sep=chr(10))' $stage)
    if ($LASTEXITCODE -ne 0 -or -not $hashes.Count) { throw 'Falha na auditoria de arquivos do instalador.' }
} finally { Pop-Location }
[IO.File]::WriteAllLines($manifest, $hashes, (New-Object Text.UTF8Encoding($false)))
New-Item -ItemType Directory -Path $output -Force | Out-Null
if ($BuildType -eq 'LocalPersonal') {
    $installerName = "SetupCoach-$versionSlug-Pessoal-Windows-x64-Setup.exe"
    $personalBuildDefine = '/DPersonalBuild=1'
    $stablePersonalDefine = ''
    $productName = 'Setup Coach RC1 (Pessoal)'
    $installDirectory = '{localappdata}\Programs\SetupCoach-RC1'
    $startMenuGroup = 'Setup Coach RC1 (Pessoal)'
    $fileVersionLabel = $hostFileVersion
} elseif ($BuildType -in @('LocalPersonalStableCandidate', 'LocalPersonalStable')) {
    $personalBuildDefine = ''
    $stablePersonalDefine = '/DStablePersonalBuild=1'
    $productName = 'Setup Coach 0.22.0 (Pessoal)'
    $installDirectory = '{localappdata}\Programs\SetupCoach-0.22.0'
    $startMenuGroup = 'Setup Coach 0.22.0 (Pessoal)'
    $fileVersionLabel = $hostFileVersion
    if ($BuildType -eq 'LocalPersonalStableCandidate') {
        $installerName = "SetupCoach-$versionSlug-CANDIDATA-Pessoal-Windows-x64-Setup.exe"
    } else {
        $installerName = "SetupCoach-$versionSlug-Pessoal-Windows-x64-Setup.exe"
    }
} else {
    $installerName = "SetupCoach-$versionSlug-Windows-x64-Setup.exe"
    $personalBuildDefine = ''
    $stablePersonalDefine = ''
    $productName = 'SOMON'
    $installDirectory = '{localappdata}\Programs\SetupCoach'
    $startMenuGroup = 'Setup Coach'
    $fileVersionLabel = $hostFileVersion
}
$installer = Join-Path $output $installerName
if (Test-Path -LiteralPath $installer) {
    throw "O artefato já existe e não será sobrescrito: $installer"
}
$installerBaseName = [IO.Path]::GetFileNameWithoutExtension($installerName)
$isccArgs = @("/DStageDir=$stage", "/DBootstrapper=$([IO.Path]::GetFullPath($WebViewBootstrapper))", "/DPackageVersion=$version", "/DPackageFileVersion=$fileVersionLabel", "/DPackageFileName=$installerBaseName", "/DProductName=$productName", "/DInstallDirectory=$installDirectory", "/DStartMenuGroup=$startMenuGroup", "/O$output")
if ($personalBuildDefine) { $isccArgs += $personalBuildDefine }
if ($stablePersonalDefine) { $isccArgs += $stablePersonalDefine }
& $Iscc @isccArgs (Join-Path $PSScriptRoot 'SetupCoach.iss')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar instalador.' }
$installerHash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash
[IO.File]::WriteAllText("$installer.sha256", "$installerHash  $([IO.Path]::GetFileName($installer))`r`n", (New-Object Text.UTF8Encoding($false)))
Write-Output "Instalador criado: $installer"
Write-Output "SHA256: $installerHash"
$manifestHash = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash
$fileCount = (Get-Content -LiteralPath $manifest | Measure-Object -Line).Lines
$recordPath = "$installer.build.txt"
$buildRecord = @(
    "Version=$version"
    "BuildType=$BuildType"
    "HostFileVersion=$hostFileVersion"
    "BuiltUtc=$([DateTime]::UtcNow.ToString('o'))"
    "Installer=$([IO.Path]::GetFileName($installer))"
    "InstallerBytes=$((Get-Item -LiteralPath $installer).Length)"
    "InstallerSHA256=$installerHash"
    "StageFiles=$fileCount"
    "StageManifestSHA256=$manifestHash"
    "InstallerSignature=$((Get-AuthenticodeSignature -LiteralPath $installer).Status)"
    'DistributionPolicy=Personal validation only; third-party gate remains unchanged'
)
[IO.File]::WriteAllLines($recordPath, $buildRecord, (New-Object Text.UTF8Encoding($false)))
Write-Output "Registro de compilacao: $recordPath"
