# Slice 4b helper. Works ONLY on the scratch database flashsale_scratch.
#   powershell -ExecutionPolicy Bypass -File scripts\explain_4b.ps1 -Step load
#   powershell -ExecutionPolicy Bypass -File scripts\explain_4b.ps1 -Step explain
param([Parameter(Mandatory = $true)][ValidateSet('load', 'explain')][string]$Step)
$ErrorActionPreference = 'Stop'
$psql = @('compose', 'exec', '-T', 'postgres', 'psql', '-U', 'flashsale', '-d', 'flashsale_scratch', '-X')

if ($Step -eq 'load') {
    Get-Content -Raw scripts\4b_load_data.sql | docker @psql -v ON_ERROR_STOP=1 -f -
    if ($LASTEXITCODE -ne 0) { throw "load failed" }
    return
}

$raw = 'docs\notes\4b-explain-raw.md'
$cmd = 'Get-Content -Raw scripts\4b_explain_queries.sql | docker compose exec -T postgres psql -U flashsale -d flashsale_scratch -X -f -'
"# Slice 4b raw EXPLAIN output (generated, do not edit)" | Out-File -Encoding utf8 $raw
"" | Out-File -Encoding utf8 -Append $raw
"Command: ``$cmd``" | Out-File -Encoding utf8 -Append $raw
"Database: flashsale_scratch (about 100k seats, 50k bookings, ANALYZEd). Each statement is run twice. FOR UPDATE runs inside BEGIN ... ROLLBACK." | Out-File -Encoding utf8 -Append $raw
"" | Out-File -Encoding utf8 -Append $raw
'```' | Out-File -Encoding utf8 -Append $raw
Get-Content -Raw scripts\4b_explain_queries.sql | docker @psql -f - | Out-File -Encoding utf8 -Append $raw
if ($LASTEXITCODE -ne 0) { throw "explain failed" }
'```' | Out-File -Encoding utf8 -Append $raw
