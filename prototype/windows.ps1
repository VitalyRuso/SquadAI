# Windows PowerShell 5.1. All environment changes are local to the launcher.
$ErrorActionPreference = 'Stop'
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'
Remove-Item Env:PYLAUNCHER_ALLOW_INSTALL -ErrorAction SilentlyContinue

function Find-SquadPython {
    $paths = (Get-Command py.exe, python.exe, python3.exe -CommandType Application -All -ErrorAction SilentlyContinue).Source
    $defaults = @("$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe")
    $installed = (Get-Item -Path $defaults -ErrorAction SilentlyContinue).FullName
    foreach ($path in @($paths) + @($installed)) {
        # The Windows Store placeholder can open the Store instead of running Python.
        if (!$path -or $path -like '*\Microsoft\WindowsApps\python*.exe') { continue }
        $prefix = @()
        if ((Split-Path $path -Leaf) -eq 'py.exe') { $prefix = @('-3') }
        try {
            # JSON keeps non-ASCII Windows user names intact across console encodings.
            $result = & $path @prefix -I -c 'import json, sys, venv; sys.exit(1) if sys.version_info < (3,11) else print(json.dumps(sys.executable))' 2>$null
            if ($LASTEXITCODE -ne 0 -or !$result) { continue }
            $exe = ConvertFrom-Json -InputObject $result
            if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
        } catch { continue }
    }
}

function Find-SquadOllama {
    $path = (Get-Command ollama.exe -CommandType Application -ErrorAction SilentlyContinue).Source
    if ($path) { return $path }
    $path = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
}

function Install-SquadRequirements {
    param([string[]]$Packages)
    $winget = (Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue).Source
    if (!$winget) {
        Write-Host 'No se encontró WinGet. Actualiza Instalador de aplicación desde Microsoft Store o instala los programas manualmente.'
        return $false
    }
    foreach ($package in $Packages) {
        Write-Host "Instalando $package para tu usuario..."
        & $winget install --id $package --exact --source winget --scope user --silent --no-upgrade | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Write-Host "WinGet no pudo instalar $package (código $LASTEXITCODE)."
            return $false
        }
    }
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    return $true
}

function Get-SquadRuntime {
    $python = Find-SquadPython
    $ollama = Find-SquadOllama
    $missing = @()
    if (!$python) { $missing += 'Python.Python.3.13' }
    if (!$ollama) { $missing += 'Ollama.Ollama' }

    if ($missing.Count) {
        Write-Host 'SquadAI  |  Puedes chatear sin instalar nada.'
        if (!$python) { Write-Host 'Para aportar cómputo falta Python 3.11 o superior. Se instalará Python 3.13.' }
        if (!$ollama) { Write-Host 'Para aportar cómputo falta Ollama. El modelo se descarga después, con tu permiso.' }
        $answer = Read-Host '¿Instalar lo que falta con WinGet? [S/N] (Enter para abrir solo el chat)'
        if ($answer.Trim() -notin @('s', 'si', 'sí', 'y', 'yes')) {
            Start-Process 'https://squadai-network.pages.dev/'
            return
        }
        $ok = Install-SquadRequirements $missing
        $python = Find-SquadPython
        $ollama = Find-SquadOllama
        if (!$ok -or !$python -or !$ollama) {
            if (!$python) { Write-Host 'Python: https://www.python.org/downloads/windows/' }
            if (!$ollama) { Write-Host 'Ollama: https://ollama.com/download/windows' }
            throw 'Cuando estén instalados, vuelve a abrir run.cmd para continuar.'
        }
    }
    $env:Path = (Split-Path $ollama -Parent) + ';' + $env:Path
    return $python
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        $python = Get-SquadRuntime
        if (!$python) { exit 0 }
        Write-Host 'Python y Ollama listos. Abriendo SquadAI...'
        if ($env:SQUADAI_LAUNCH_MODE -in @("modelos", "distribuir", "aportar")) { & $python "$PSScriptRoot/launch.py" $env:SQUADAI_LAUNCH_MODE }
        else { & $python "$PSScriptRoot/launch.py" }
        exit $LASTEXITCODE
    } catch {
        Write-Host $_.Exception.Message
        exit 1
    }
}
