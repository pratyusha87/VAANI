param([ValidateSet('workspace','balance','hi','hinglish','kb','repeat','card')][string[]]$Scenarios = @('workspace'))
$ErrorActionPreference = 'Stop'
$env:TEST_ONLY_OPERATOR = [guid]::NewGuid().ToString('N')
$env:TEST_ONLY_RUN = [guid]::NewGuid().ToString('N')
New-Item -ItemType Directory -Force .vaani | Out-Null
$VaaniRoot = (Get-Location).Path
$VaaniPython = Join-Path $VaaniRoot '.venv/Scripts/python.exe'
$VaaniShots = Join-Path $VaaniRoot ('.vaani/rehearsal-' + $env:TEST_ONLY_RUN)
Write-Output "Rehearsal evidence: $VaaniShots"
$VaaniChrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
if (Get-NetTCPConnection -State Listen -LocalPort 15173,18000 -ErrorAction SilentlyContinue) { throw 'Screenshot fixture port already in use' }
$VaaniApi = Start-Process -WindowStyle Hidden -PassThru -FilePath $VaaniPython -ArgumentList '-m frontend.tests.fixture' -WorkingDirectory $VaaniRoot -RedirectStandardOutput (Join-Path $VaaniRoot '.vaani/screenshot-api.out') -RedirectStandardError (Join-Path $VaaniRoot '.vaani/screenshot-api.err')
$VaaniUi = Start-Process -WindowStyle Hidden -PassThru -FilePath (Get-Command node.exe).Source -ArgumentList 'frontend/tests/serve.mjs' -WorkingDirectory $VaaniRoot -RedirectStandardOutput (Join-Path $VaaniRoot '.vaani/screenshot-ui.out') -RedirectStandardError (Join-Path $VaaniRoot '.vaani/screenshot-ui.err')
try {
 $VaaniHealthy = $false
 foreach ($VaaniTry in 1..100) {
  if ((curl.exe --silent --noproxy '*' --max-time 1 'http://127.0.0.1:15173/api/test-only') -like "*$env:TEST_ONLY_RUN*") { $VaaniHealthy = $true; break }
  Start-Sleep -Milliseconds 300
 }
 if (-not $VaaniHealthy) { Get-Content '.vaani/screenshot-api.err','.vaani/screenshot-ui.err' -Tail 12; throw 'Fixture not ready' }
 foreach ($VaaniLocale in $Scenarios) {
   $VaaniProfile = Join-Path $VaaniRoot ('.vaani/shot-profile-' + [guid]::NewGuid().ToString('N'))
   $VaaniClip = if ($VaaniLocale -eq 'repeat') { 'balance' } else { $VaaniLocale }
   $VaaniAudio = Join-Path $VaaniRoot ".vaani/v2-$VaaniClip-fixture.wav"
   $VaaniArgs = @('--headless=new','--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run','--autoplay-policy=no-user-gesture-required','--remote-debugging-port=0','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream',"`"--user-data-dir=$VaaniProfile`"","`"--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost`"",'about:blank')
   if ($VaaniLocale -ne 'workspace') {
     if ($VaaniLocale -eq 'card' -and !(Test-Path -LiteralPath $VaaniAudio)) {
       & $VaaniPython -m frontend.tests.card_clip
       if ($LASTEXITCODE -ne 0) { throw 'Synthetic card clip generation failed' }
     }
     if ($VaaniLocale -eq 'hi') { $VaaniAudio = Join-Path $VaaniRoot '.vaani/release-hi-fixture.wav' }
     if (!(Test-Path -LiteralPath $VaaniAudio)) { throw 'Missing optional synthetic audio fixture' }
     if ($VaaniLocale -ne 'repeat') { $VaaniAudio += '%noloop' }
     $VaaniArgs += "`"--use-file-for-fake-audio-capture=$VaaniAudio`""
   }
   $VaaniBrowser = Start-Process -WindowStyle Hidden -PassThru -FilePath $VaaniChrome -ArgumentList $VaaniArgs
   try {
     & node.exe 'frontend/tests/workspace.mjs' $VaaniProfile $VaaniLocale $VaaniShots
     if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
   } finally {
     if (-not $VaaniBrowser.HasExited) { Stop-Process -Id $VaaniBrowser.Id -ErrorAction SilentlyContinue }
   }
 }
} finally {
 if (-not $VaaniApi.HasExited) { Stop-Process -Id $VaaniApi.Id -ErrorAction SilentlyContinue }
 if (-not $VaaniUi.HasExited) { Stop-Process -Id $VaaniUi.Id -ErrorAction SilentlyContinue }
}
