# Fixed local WinRT bridge. Stdin is plain JSON, stdout is a WAV stream.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
[void][Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$taskMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
    $_.GetGenericArguments().Length -eq 1 -and $_.GetParameters().Length -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -like 'IAsyncOperation*'
} | Select-Object -First 1
$awaitStream = $taskMethod.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
$names = @{male = 'Microsoft Kangkang'; female = 'Microsoft Yaoyao'; calm = 'Microsoft Huihui'}
$choice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices |
    Where-Object { $_.DisplayName -eq $names[$req.voice] } |
    Select-Object -First 1
if (!$choice) { exit 3 }
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
try {
    $synth.Voice = $choice
    $synth.Options.SpeakingRate = [double]$req.rate
    $op = $synth.SynthesizeTextToStreamAsync([string]$req.text)
    $task = $awaitStream.Invoke($null, @($op))
    $task.Wait()
    $stream = [IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($task.Result)
    try { $stream.CopyTo([Console]::OpenStandardOutput()) }
    finally { $stream.Dispose() }
} finally { $synth.Dispose() }
