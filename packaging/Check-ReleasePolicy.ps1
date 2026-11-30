param([Parameter(Mandatory=$true)][string]$PolicyPath)
$ErrorActionPreference='Stop'
$policy=Get-Content -LiteralPath $PolicyPath -Raw | ConvertFrom-Json
if ($policy.third_party_distribution_approved -ne $true -or
    $policy.riot_product_registration_verified -ne $true) {
    throw 'Pacote para terceiros bloqueado: revisão e registro aplicáveis da Riot ainda não foram verificados.'
}
