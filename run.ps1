# Starts the API server (port 5080) and the React client (port 5173) in separate PowerShell windows.
# Mode: real (Anthropic API) if ANTHROPIC_API_KEY is set in .env or the environment, otherwise mock.
$root = $PSScriptRoot

Start-Process powershell -WorkingDirectory (Join-Path $root 'server') -ArgumentList @(
    '-NoExit', '-Command', 'uv run uvicorn app.main:app --port 5080'
)
Start-Process powershell -WorkingDirectory $root -ArgumentList @(
    '-NoExit', '-Command', 'npm run dev --prefix client'
)

Write-Host 'Server: http://localhost:5080  (health: http://localhost:5080/api/health)'
Write-Host 'Client: http://localhost:5173'
