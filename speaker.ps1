# UTF-8 JSON protocol over stdin/stdout. Uses installed offline Windows voices.
# Invoked with -Command by speech.py; it does not change execution policies.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$synth = $null
try {
    Add-Type -AssemblyName System.Speech
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $synth.SetOutputToDefaultAudioDevice()
    $voices = @($synth.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object {
        @{ name = $_.VoiceInfo.Name; culture = $_.VoiceInfo.Culture.Name }
    })
    $preferred = $voices | Where-Object { $_.culture -eq 'pt-BR' } | Select-Object -First 1
    if (-not $preferred) { $preferred = $voices | Where-Object { $_.culture -like 'pt-*' } | Select-Object -First 1 }
    if ($preferred) { $synth.SelectVoice($preferred.name) }
    [Console]::WriteLine((@{type='ready'; voices=$voices; selected=$synth.Voice.Name} | ConvertTo-Json -Depth 4 -Compress))
    while ($null -ne ($line = [Console]::ReadLine())) {
        try {
            $cmd = $line | ConvertFrom-Json
            if ($cmd.type -eq 'stop') { break }
            if ($cmd.type -eq 'cancel') { $synth.SpeakAsyncCancelAll(); continue }
            if ($cmd.type -ne 'speak') { continue }
            $synth.SpeakAsyncCancelAll()
            if ($cmd.voice -and ($voices | Where-Object { $_.name -eq $cmd.voice })) {
                $synth.SelectVoice([string]$cmd.voice)
            }
            $synth.Volume = [Math]::Max(0, [Math]::Min(100, [int]$cmd.volume))
            $synth.Rate = [Math]::Max(-5, [Math]::Min(5, [int]$cmd.rate))
            $text = [string]$cmd.text
            if ($text.Length -gt 600) { $text = $text.Substring(0,600) }
            # Plain text only: no SSML, shell interpolation or model-generated commands.
            if ($text.Length -gt 0) { $null = $synth.SpeakAsync($text) }
        } catch {
            [Console]::WriteLine((@{type='error'; message='A voz do Windows não conseguiu reproduzir este aviso.'} | ConvertTo-Json -Compress))
        }
    }
} catch {
    [Console]::WriteLine((@{type='error'; message='Não foi possível iniciar uma voz instalada do Windows.'} | ConvertTo-Json -Compress))
} finally {
    if ($null -ne $synth) { $synth.SpeakAsyncCancelAll(); $synth.Dispose() }
}
