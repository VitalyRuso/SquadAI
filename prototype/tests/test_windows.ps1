# Exercise the launcher without installing software or opening a real browser.
. "$PSScriptRoot/../windows.ps1"

if ($env:OS -eq 'Windows_NT') {
    if (!(Find-SquadPython)) { throw 'Unable to detect Python on the Windows runner.' }
    # Exercise both .cmd files with a fake Ollama path and no browser or download.
    $dir = Join-Path $env:TEMP ("SquadAI test " + [guid]::NewGuid())
    $oldPath = $env:Path
    New-Item -ItemType Directory -Path "$dir/prototype" | Out-Null
    Push-Location $dir
    try {
        Copy-Item "$PSScriptRoot/../../run.cmd", "$PSScriptRoot/../../squadai.cmd" .
        Copy-Item "$PSScriptRoot/../windows.ps1" prototype
        New-Item -ItemType File -Path ollama.exe | Out-Null
        $env:Path = "$dir;$env:Path"
        Set-Content prototype/launch.py 'from pathlib import Path; Path("launched").touch()' -Encoding ASCII
        .\run
        if ($LASTEXITCODE -ne 0 -or !(Test-Path launched)) { throw 'Short launcher failed' }
        Set-Content prototype/launch.py 'import sys; assert sys.argv[1:] == ["modelos"]' -Encoding ASCII
        .\run modelos
        if ($LASTEXITCODE -ne 0) { throw 'Models launcher failed' }
        foreach ($mode in @('aportar', 'distribuir')) {
            Set-Content prototype/launch.py "import sys; assert sys.argv[1:] == ['$mode']" -Encoding ASCII
            .\run $mode
            if ($LASTEXITCODE -ne 0) { throw 'Distributed launcher failed' }
        }
    } finally {
        $env:Path = $oldPath
        Pop-Location
        Remove-Item -LiteralPath $dir -Recurse -Force
    }
}

function Read-Host { return $script:answer }
function Start-Process {
    if ($args[0] -ne 'https://squadai-network.pages.dev/') { throw 'Unexpected URL' }
    $script:chat = $true
}
function Find-SquadPython { if ($script:pythonReady) { return 'C:/Python 313/python.exe' } }
function Find-SquadOllama { if ($script:ollamaReady) { return 'C:/Program Files/Ollama/ollama.exe' } }
function Get-Command {
    if ($args[0] -eq 'winget.exe' -and $script:hasWinget) { return @{Source='Invoke-TestWinget'} }
}
function Invoke-TestWinget {
    if (($args -join ' ') -notmatch '^install --id (Python\.Python\.3\.13|Ollama\.Ollama) --exact --source winget --scope user --silent --no-upgrade$') {
        throw 'Unexpected WinGet command'
    }
    $script:installed += $args[2]
    $global:LASTEXITCODE = $script:installExit
    if ($script:installExit -or $script:invisible) { return }
    if ($args[2] -eq 'Ollama.Ollama') { $script:ollamaReady = $true }
    else { $script:pythonReady = $true }
}

$hasWinget = $true
$installExit = 0
$answer = 'S'
foreach ($case in @('both', 'python', 'ollama', 'neither', 'decline', 'no-winget', 'failed', 'unavailable')) {
    $installed = @()
    $chat = $false
    $pythonReady = $case -in @('both','python')
    $ollamaReady = $case -in @('both','ollama')
    $hasWinget = $case -ne 'no-winget'
    $invisible = $case -eq 'unavailable'
    $installExit = [int]($case -eq 'failed')
    $answer = if ($case -eq 'decline') { '' } else { 'S' }
    $failure = $false
    try { $runtime = Get-SquadRuntime }
    catch {
        if ($_.Exception.Message -notlike '*run.cmd*') { throw }
        $failure = $true
    }
    if ($failure -ne ($case -in @('no-winget','failed','unavailable'))) { throw "Unexpected outcome: $case" }
    if ($chat -ne ($case -eq 'decline')) { throw "Unexpected chat-only selection: $case" }
    if (!$failure -and !$chat -and $runtime -ne 'C:/Python 313/python.exe') { throw "Missing runtime: $case" }
    $expected = switch ($case) {
        'python' { 'Ollama.Ollama' }
        'ollama' { 'Python.Python.3.13' }
        'failed' { 'Python.Python.3.13' }
        'neither' { 'Python.Python.3.13 Ollama.Ollama' }
        'unavailable' { 'Python.Python.3.13 Ollama.Ollama' }
        default { '' }
    }
    if (($installed -join ' ') -ne $expected) { throw "Unexpected installations: $case" }
    Write-Host "PASS $case"
}
