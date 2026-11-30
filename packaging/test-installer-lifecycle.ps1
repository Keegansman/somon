param(
    [Parameter(Mandatory=$true)][string]$StageDirectory,
    [Parameter(Mandatory=$true)][string]$StableInstaller,
    [string]$Iscc = (Join-Path $PSScriptRoot '../build/tools/inno/ISCC.exe'),
    [string]$WebViewBootstrapper = (Join-Path $PSScriptRoot '../build/tools/MicrosoftEdgeWebview2Setup.exe')
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$stage = [IO.Path]::GetFullPath($StageDirectory)
$stableSetup = [IO.Path]::GetFullPath($StableInstaller)
$isccPath = [IO.Path]::GetFullPath($Iscc)
$bootstrap = [IO.Path]::GetFullPath($WebViewBootstrapper)
foreach ($path in @($stage, $stableSetup, $isccPath, $bootstrap)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Recurso ausente para teste isolado: $path" }
}
$tempBase = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
$sandbox = Join-Path $tempBase ('setupcoach-installer-test-' + [Guid]::NewGuid().ToString('N'))
$resolvedSandbox = [IO.Path]::GetFullPath($sandbox)
if (-not $resolvedSandbox.StartsWith($tempBase, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'A pasta temporária de teste está fora de %TEMP%.'
}
$app = Join-Path $sandbox 'install'
$output = Join-Path $sandbox 'setups'
$data = Join-Path $sandbox 'LocalData/SetupCoach-0.22.0'
$startMenu = 'Setup Coach Lifecycle Test ' + [Guid]::NewGuid().ToString('N')
$appId = '{F7B32957-7D3D-41E5-9D90-220000000022}_is1'
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId"
$sourceIss = Join-Path $PSScriptRoot 'SetupCoach.iss'
$sourceHash = (Get-FileHash -LiteralPath $sourceIss -Algorithm SHA256).Hash
$testIss = Join-Path $sandbox 'SetupCoach.LifecycleTest.iss'
$installLog = Join-Path $sandbox 'install.log'
$uninstallLog = Join-Path $sandbox 'uninstall.log'

function Invoke-Setup([string]$File, [string[]]$Arguments, [string]$LogPath) {
    $args = @('/SP-', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') + $Arguments
    if ($LogPath) { $args += "/LOG=$LogPath" }
    $process = Start-Process -FilePath $File -ArgumentList $args -Wait -PassThru -WindowStyle Hidden
    if ($process.ExitCode -ne 0) { throw "Installer/uninstaller terminou com código $($process.ExitCode): $File" }
}

try {
    if (Test-Path -LiteralPath $uninstallKey) {
        throw "A identidade de teste já existe no registro do usuário: $uninstallKey"
    }
    New-Item -ItemType Directory -Path $sandbox,$output,$data -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path $data 'settings.json'), '{"isolatedFixture":true}', (New-Object Text.UTF8Encoding($false)))
    [IO.File]::WriteAllText((Join-Path $data 'history.json'), '{"games":[]}', (New-Object Text.UTF8Encoding($false)))
    $fixtureHash = @{}
    foreach ($name in @('settings.json','history.json')) {
        $fixtureHash[$name] = (Get-FileHash -LiteralPath (Join-Path $data $name) -Algorithm SHA256).Hash
    }

    $iss = [IO.File]::ReadAllText($sourceIss)
    $iss = $iss.Replace('AppMutex=Local\SetupCoach.Desktop', 'AppMutex=Local\SetupCoach.LifecycleTest')
    $iss = $iss.Replace("CheckForMutexes('Local\SetupCoach.Desktop')", "CheckForMutexes('Local\SetupCoach.LifecycleTest')")
    $iss = $iss.Replace("ExpandConstant('{localappdata}\SetupCoach\running.lock')", "ExpandConstant('{tmp}\setupcoach-lifecycle-test.lock')")
    if ($iss -match 'Local\\SetupCoach\.Desktop|\{localappdata\}\\SetupCoach\\running\.lock') {
        throw 'Não foi possível redirecionar todas as travas para o harness temporário.'
    }
    [IO.File]::WriteAllText($testIss, $iss, (New-Object Text.UTF8Encoding($false)))

    $common = @("/DStageDir=$stage", "/DBootstrapper=$bootstrap", '/DStablePersonalBuild=1',
        '/DPackageFileVersion=0.22.0.0', '/DProductName=Setup Coach Lifecycle Test',
        "/DInstallDirectory=$app", "/DStartMenuGroup=$startMenu", "/O$output")
    $older = Join-Path $output 'SetupCoach-0.21.99-Validation.exe'
    & $isccPath @common '/DPackageVersion=0.21.99' '/DPackageFileName=SetupCoach-0.21.99-Validation' $testIss
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao compilar o instalador fixture 0.21.99.' }
    Invoke-Setup $older @("/DIR=$app") ''
    if (-not (Test-Path (Join-Path $app 'history_store.py')) -or -not (Test-Path (Join-Path $app 'desktop/SetupCoach.exe'))) {
        throw 'Instalação inicial fixture incompleta.'
    }
    $display = (Get-ItemProperty -LiteralPath $uninstallKey).DisplayVersion
    if ($display -ne '0.21.99') { throw "Versão fixture inesperada após instalação inicial: $display" }

    Invoke-Setup $stableSetup @("/DIR=$app") $installLog
    if ((Get-ItemProperty -LiteralPath $uninstallKey).DisplayVersion -ne '0.22.0') {
        throw 'Atualização fixture não registrou 0.22.0.'
    }
    Invoke-Setup $stableSetup @("/DIR=$app") $installLog
    if ((Get-ItemProperty -LiteralPath $uninstallKey).DisplayVersion -ne '0.22.0') {
        throw 'Reinstalação fixture não manteve a versão 0.22.0.'
    }

    $uninstaller = Join-Path $app 'unins000.exe'
    if (-not (Test-Path -LiteralPath $uninstaller)) { throw 'Desinstalador Inno não foi criado.' }
    Invoke-Setup $uninstaller @() $uninstallLog
    if (Test-Path -LiteralPath $uninstallKey) { throw 'A chave de desinstalação permaneceu após remover a instalação temporária.' }
    if (Test-Path -LiteralPath (Join-Path $app 'server.py')) { throw 'Arquivos do aplicativo permaneceram após desinstalação.' }
    foreach ($name in @('settings.json','history.json')) {
        $path = Join-Path $data $name
        if (-not (Test-Path -LiteralPath $path) -or (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $fixtureHash[$name]) {
            throw "Dados fixture foram alterados ou removidos: $name"
        }
    }
    if ((Get-FileHash -LiteralPath $sourceIss -Algorithm SHA256).Hash -ne $sourceHash) {
        throw 'O script Inno de produção foi alterado pelo harness.'
    }
    Write-Output 'PASS isolated Inno lifecycle: 0.21.99 fixture install, stable package upgrade, exact-package reinstall/uninstall, and data sentinel preservation.'
    Write-Output 'NOTE only the 0.21.99 fixture used a temporary lock name; the stable candidate installer ran with its production mutex and lock logic.'
}
finally {
    if (Test-Path -LiteralPath $uninstallKey) {
        throw "A chave temporária permaneceu; preservando o sandbox para inspeção: $sandbox"
    }
    if (Test-Path -LiteralPath $resolvedSandbox) {
        $resolvedTarget = [IO.Path]::GetFullPath($resolvedSandbox)
        if ($resolvedTarget.StartsWith($tempBase, [StringComparison]::OrdinalIgnoreCase) -and
            (Split-Path $resolvedTarget -Leaf) -like 'setupcoach-installer-test-*') {
            Remove-Item -LiteralPath $resolvedTarget -Recurse -Force
        } else {
            throw "Recusa de limpeza fora do sandbox temporário validado: $resolvedTarget"
        }
    }
}
