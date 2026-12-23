"""Offline Windows dictation fallback using an in-memory WAV, never the microphone."""

import base64
import io
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import wave

import numpy as np


# This is fixed program text. Audio is passed through stdin, never interpolated
# into PowerShell commands. No execution-policy override or saved recordings.
SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$recognizer = New-Object System.Speech.Recognition.SpeechRecognitionEngine([System.Globalization.CultureInfo]::GetCultureInfo('en-US'))
$stream = $null
try {
    $recognizer.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    # A small search vocabulary helps recognize the unusual filename README.
    # General dictation remains available; app-launch requests are not forced
    # into a closed command grammar.
    $builder = New-Object System.Speech.Recognition.GrammarBuilder
    $builder.Culture = [System.Globalization.CultureInfo]::GetCultureInfo('en-US')
    $builder.Append('find file read me')
    $recognizer.LoadGrammar((New-Object System.Speech.Recognition.Grammar($builder)))
    $data = [Console]::In.ReadToEnd().Trim()
    $text = ''
    if ($data.Length -gt 0) {
        $bytes = [Convert]::FromBase64String($data)
        $stream = New-Object System.IO.MemoryStream(,$bytes)
        $recognizer.SetInputToWaveStream($stream)
        $result = $recognizer.Recognize([TimeSpan]::FromSeconds(5))
        if ($null -ne $result) { $text = $result.Text }
    }
    @{text=$text} | ConvertTo-Json -Compress
} finally {
    $recognizer.Dispose()
    if ($null -ne $stream) { $stream.Dispose() }
}
"""


class WindowsSpeechModel:
    def __init__(self):
        self._run('')  # Verify English recognizer without opening any input device.

    @staticmethod
    def _run(payload):
        executable = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        result = subprocess.run(
            [str(executable), '-NoProfile', '-NonInteractive', '-Command', SCRIPT],
            input=payload, capture_output=True, text=True, timeout=40,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if result.returncode:
            raise RuntimeError('Windows English speech recognition unavailable: ' + result.stderr.strip()[:1200])
        return json.loads(result.stdout)['text']

    def transcribe(self, audio, **kwargs):
        if not isinstance(audio, np.ndarray) or audio.ndim != 1 or not np.isfinite(audio).all():
            raise ValueError('Windows recognition requires a finite mono audio array.')
        if len(audio) > 16000 * 30:
            raise ValueError('Recording exceeds 30 seconds.')
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(16000)
            output.writeframes((np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes())
        text = self._run(base64.b64encode(buffer.getvalue()).decode('ascii'))
        return [SimpleNamespace(text=text)], None
