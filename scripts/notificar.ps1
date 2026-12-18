# Mostra uma notificacao (toast) do Windows. Os textos chegam por variaveis de ambiente
# (TOAST_TITULO, TOAST_TEXTO, TOAST_ARQUIVO) para evitar problemas de aspas e acentos:
# o Windows PowerShell 5.1 le scripts sem BOM como ANSI, por isso este arquivo e so ASCII.
# Precisa rodar no powershell.exe (5.1), que tem acesso as APIs WinRT de notificacao.

$titulo = [Security.SecurityElement]::Escape($env:TOAST_TITULO)
$texto = [Security.SecurityElement]::Escape($env:TOAST_TEXTO)
$acao = ""
if ($env:TOAST_ARQUIVO) {
    $uri = [Security.SecurityElement]::Escape(([Uri]$env:TOAST_ARQUIVO).AbsoluteUri)
    $acao = "<actions><action content=`"Abrir planilha`" activationType=`"protocol`" arguments=`"$uri`"/></actions>"
    $launch = " activationType=`"protocol`" launch=`"$uri`""
}

$xmlTexto = "<toast$launch><visual><binding template=`"ToastGeneric`"><text>$titulo</text><text>$texto</text></binding></visual>$acao</toast>"

[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null

$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($xmlTexto)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)

# AppUserModelID do proprio Windows PowerShell: dispensa registrar um aplicativo so para notificar.
$appId = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
