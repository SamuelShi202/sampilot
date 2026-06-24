param(
  [string]$ProxyUrl = "http://10.144.1.10:8080",
  [string]$NoProxy = "localhost,127.0.0.1,chroma,redis,mongo,backend,frontend"
)

$ErrorActionPreference = "Stop"

Write-Host "Using proxy for image pull only: $ProxyUrl"

$env:HTTP_PROXY = $ProxyUrl
$env:HTTPS_PROXY = $ProxyUrl
$env:NO_PROXY = $NoProxy

try {
  docker compose pull
  Write-Host "Image pull completed."
}
finally {
  Remove-Item Env:HTTP_PROXY -ErrorAction SilentlyContinue
  Remove-Item Env:HTTPS_PROXY -ErrorAction SilentlyContinue
  Remove-Item Env:NO_PROXY -ErrorAction SilentlyContinue
  Write-Host "Proxy variables removed from current shell."
}
