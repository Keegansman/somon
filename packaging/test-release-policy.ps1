$ErrorActionPreference='Stop'
$checker=Join-Path $PSScriptRoot 'Check-ReleasePolicy.ps1'
$current=Join-Path $PSScriptRoot 'RELEASE_POLICY.json'
$temp=Join-Path ([IO.Path]::GetTempPath()) ('setup-coach-policy-' + [Guid]::NewGuid().ToString('N') + '.json')
try {
    $rejected=$false
    try { & $checker -PolicyPath $current } catch { $rejected=$true }
    if (-not $rejected) { throw 'Current policy unexpectedly permits third-party packaging.' }
    Set-Content -LiteralPath $temp -Encoding utf8 -Value '{"third_party_distribution_approved":true,"riot_product_registration_verified":true}'
    & $checker -PolicyPath $temp
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw 'Approved fixture was rejected.' }
    Write-Output 'PASS release gate rejects unverified state and accepts approved fixture.'
}
finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force }
}
