<#
  Rehearse the promotion on your laptop with the three local databases.

  Setup:      docker compose -f docker-compose.local.yml up -d
  Examples:
    .\scripts\promote-local.ps1 -Env dev                 # dev gets everything (V4)
    .\scripts\promote-local.ps1 -Env staging -Target 3   # staging is one version behind
    .\scripts\promote-local.ps1 -Env production -Target 2
    .\scripts\promote-local.ps1 -Env all                 # promote dev -> staging -> production
    .\scripts\promote-local.ps1 -Env status              # show what version each environment is on
#>
param(
    [Parameter(Mandatory)][ValidateSet("dev", "staging", "production", "all", "status")] [string]$Env,
    [string]$Target = "latest"
)

$ports = @{ dev = 5433; staging = 5434; production = 5435 }
$sql = (Resolve-Path "$PSScriptRoot\..\db\migrations").Path

function Invoke-Flyway($name, $command) {
    $args = @("run", "--rm", "-v", "${sql}:/flyway/sql:ro", "flyway/flyway:10",
              "-url=jdbc:postgresql://host.docker.internal:$($ports[$name])/app",
              "-user=postgres", "-password=postgres", "-connectRetries=10", "-cleanDisabled=true")
    if ($command -eq "migrate" -and $Target -ne "latest") { $args += "-target=$Target" }
    $args += $command
    Write-Host "`n=== $name : flyway $command ===" -ForegroundColor Cyan
    docker @args
    if ($LASTEXITCODE -ne 0) { throw "Flyway failed for $name" }
}

switch ($Env) {
    "status" { foreach ($e in "dev", "staging", "production") { Invoke-Flyway $e "info" } }
    "all"    { foreach ($e in "dev", "staging", "production") { Invoke-Flyway $e "migrate"; Invoke-Flyway $e "validate" } }
    default  { Invoke-Flyway $Env "migrate"; Invoke-Flyway $Env "info" }
}
