"""Offline generated speech only. Exercise the sample workflow in a temporary folder."""
from pathlib import Path
import shutil
import sys
import tempfile
import time
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import sample_report
from jarvis.chat import ChatSession
from jarvis.voice import VoiceEngine
from scripts.check_screen_hud import synthetic_question


def main():
    engine = VoiceEngine()
    session = ChatSession(client=Mock())
    commands = [
        ('Create a sample sales report by region', 'group by region'),
        ('Group by item instead', 'group by item'),
        ('Pause report', 'Report paused'),
        ('Resume report', 'group by item'),
        ('Next report step', '1/3'),
        ('Report status', '1/3'),
        ('Stop report', 'Report stopped'),
        ('Create a sample sales report by region', 'group by region'),
        ('Cancel report', 'Report stopped'),
        ('Create a sample sales report by region', 'group by region'),
        ('Group by item instead', 'group by item'),
        ('Confirm report', '431.00'),
    ]
    with tempfile.TemporaryDirectory(prefix='jarvis-report-voice-') as tmp:
        workspace = Path(tmp)
        (workspace/'fixtures').mkdir()
        shutil.copyfile(sample_report.ROOT/'fixtures/sample_sales.html',
                        workspace/'fixtures/sample_sales.html')

        def turn(*args):
            answer, proposal = sample_report.report_turn(*args, root=workspace)
            if answer is None:
                raise RuntimeError('Unrecognized test phrase')
            return answer, proposal

        with patch('jarvis.chat.report_turn', side_effect=turn):
            for phrase, expected in commands:
                pcm = synthetic_question(phrase)
                start = time.monotonic()
                text = engine.transcribe(pcm)
                if text.strip(' .?!').casefold() != phrase.casefold():
                    raise RuntimeError(f'Unexpected synthetic transcript for {phrase!r}: {text!r}')
                answer = session.ask(text)
                if expected not in answer:
                    raise RuntimeError(f'Unexpected result for {phrase!r}: {answer!r}')
                print(phrase, round(time.monotonic() - start, 2), 's', flush=True)
                folder = workspace / 'data/sample-reports'
                if (folder/'region').exists() or ((folder/'item/sales.fods').exists()
                                                  != (phrase == 'Confirm report')):
                    raise RuntimeError('Unexpected report side effects')
        session.client.chat.assert_not_called()
        if sample_report.run_report('item', root=workspace, inspect_only=True).verified != 3:
            raise RuntimeError('Incomplete report')
        print('Generated speech, correction, pause, recovery, cancellation and approval passed')


if __name__ == '__main__':
    main()
