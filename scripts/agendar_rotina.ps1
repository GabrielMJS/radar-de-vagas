# Registra (ou atualiza) a tarefa no Agendador de Tarefas do Windows: 1x ao dia, 09:00.
# Para remover:
#   Unregister-ScheduledTask -TaskName "<nome>" -Confirm:$false
$nome = "Radar de Vagas"
$script = Join-Path $PSScriptRoot "executar_rotina.ps1"

$acao = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory (Split-Path -Parent $PSScriptRoot)

$gatilhos = @(
    New-ScheduledTaskTrigger -Daily -At "09:00"
)

# StartWhenAvailable: se o PC estava desligado/suspenso no horário, roda assim que possível.
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilhos -Settings $config `
    -Description "Busca vagas, calcula score, prepara candidaturas e atualiza a planilha (radar-de-vagas)." -Force |
    Select-Object TaskName, State
