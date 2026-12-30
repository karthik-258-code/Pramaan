# Starts Pramaan at http://localhost:8080. Reads the Nebius key from your Windows user settings.
# Use -Reset to load the documents again, and -StandIn to test without calling the AI.
param([switch]$Reset, [switch]$StandIn)
Set-Location $PSScriptRoot
$env:NEBIUS_API_KEY = [Environment]::GetEnvironmentVariable('NEBIUS_API_KEY', 'User')
if (-not $env:NEBIUS_API_KEY -and -not $StandIn) { Write-Warning 'NEBIUS_API_KEY is not set. Students will get document links instead of written answers.' }
$files = @('-f', 'docker-compose.yml')
if ($StandIn) { $files += @('-f', 'docker-compose.test.yml') }
docker compose @files up -d --build db redis
if ($Reset) { docker compose @files run --rm --build api python -m app.seed --reset } else { docker compose @files run --rm --build api python -m app.seed }
docker compose @files up -d --build
Write-Host 'Pramaan is running at http://localhost:8080'
