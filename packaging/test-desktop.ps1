param([string]$SdkDirectory = (Join-Path $PSScriptRoot '../build/tools/webview2-sdk'))
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$core = Join-Path $SdkDirectory 'lib/net462/Microsoft.Web.WebView2.Core.dll'
$forms = Join-Path $SdkDirectory 'lib/net462/Microsoft.Web.WebView2.WinForms.dll'
foreach ($file in @($compiler, $core, $forms)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Requisito ausente: $file" }
}
$tempBase = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$temporary = [IO.Path]::GetFullPath((Join-Path $tempBase ('SetupCoach-native-tests-' + [Guid]::NewGuid().ToString('N'))))
New-Item -ItemType Directory -Path $temporary | Out-Null
try {
    $executable = Join-Path $temporary 'NativeContractTests.exe'
    & $compiler /nologo /target:exe /platform:x64 /main:NativeContractTests "/out:$executable" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "/reference:$core" "/reference:$forms" (Join-Path $root 'desktop/CoachWindow.cs') (Join-Path $root 'tests/native_contract_tests.cs')
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao compilar os testes nativos.' }
    Copy-Item -LiteralPath $core, $forms -Destination $temporary
    & $executable
    if ($LASTEXITCODE -ne 0) { throw 'Falha nos contratos da janela.' }
}
finally {
    # The generated test folder must remain a direct child of the system temp.
    $parent = [IO.Path]::GetDirectoryName($temporary)
    if ([String]::Equals($parent.TrimEnd('\'), $tempBase.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase) -and
        [IO.Path]::GetFileName($temporary) -match '^SetupCoach-native-tests-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $temporary -Recurse -Force
    }
}
