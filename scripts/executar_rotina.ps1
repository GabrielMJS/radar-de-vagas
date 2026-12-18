# Executa a rotina de candidaturas e grava a saída em output/logs/rotina_AAAA-MM-DD.log.
# Chamado pelo Agendador de Tarefas (ver agendar_rotina.ps1); também pode ser rodado à mão.
param([string]$Turno = "")

$raiz = Split-Path -Parent $PSScriptRoot
$python = Join-Path $raiz "venv\Scripts\python.exe"
$logDir = Join-Path $raiz "output\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("rotina_{0:yyyy-MM-dd}.log" -f (Get-Date))

$env:PYTHONIOENCODING = "utf-8"
# O Python escreve UTF-8; sem isto o PowerShell decodifica a saida com a pagina de codigo
# do console (850) e os acentos chegam quebrados no log quando roda pelo Agendador.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$argumentos = @("main.py")
if ($Turno) { $argumentos += @("--turno", $Turno) }

Set-Location $raiz
"`n===== $(Get-Date -Format 'dd/MM/yyyy HH:mm:ss') =====" | Out-File -FilePath $log -Append -Encoding utf8
& $python @argumentos *>&1 | Out-File -FilePath $log -Append -Encoding utf8
exit $LASTEXITCODE
