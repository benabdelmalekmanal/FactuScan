param(
    [ValidateRange(1024, 65535)]
    [int] $Port = 8000
)

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$url = "http://127.0.0.1:$Port"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Environnement Python absent. Suivez la section Installation du README."
}

$verificationPort = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
$verificationPort.ExclusiveAddressUse = $true
try {
    $verificationPort.Start()
} catch [System.Net.Sockets.SocketException] {
    throw "Port $Port indisponible. Si FactuScan tourne deja, ouvrez $url. Sinon relancez avec -Port 8001."
} finally {
    $verificationPort.Stop()
}

Push-Location -LiteralPath $PSScriptRoot
try {
    Write-Host "Apres le message Application startup complete, ouvrez $url/"
    Write-Host "Documentation $url/docs | Etat $url/api/sante | Arret Ctrl+C"
    & $python -m uvicorn main:app --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) {
        throw "Uvicorn a quitte avec le code $LASTEXITCODE."
    }
} finally {
    Pop-Location
}
