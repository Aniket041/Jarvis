import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_sgf_parts import NUMERIC, SHORT_DECODE, assess, cases, load_failed_decoder, replay, reuse_scan, run


def report(count, marker='PART', first='1'):
    return dict(status='passed', cleanup_ok=True, exit_code=0,
                output=marker + ' ' + first + '1' * (count - 1))


def generator():
    return Mock(side_effect=[dict(reason='stop', raw=json.dumps({'source': lines})) for lines in [
        ['def scan(text, i):', '    return i'],
        ['def decode(raw):', '    return raw']]])


class PartsTests(TestCase):
    def test_whitespace_retry_requires_both_misses_and_charges_failed_attempt(self):
        base = dict(baseline='sample', model_digest='test', options={}, prior_seconds=50)
        for missing in ({'\n'}, {'\n', '\t'}):
            bits = ''.join('0' if raw in missing else '1' for (raw,), _ in cases('decode'))
            failed = report(158)
            failed['output'] = 'PART ' + bits
            prior = dict(base, explicit=True, short_decode=True, escape_pairs=True)
            run(prior, Mock(), generator(), Mock(side_effect=[0, 30, 40, 60]),
                Mock(side_effect=[report(322), failed]))
            with patch.object(Path, 'read_text', return_value=json.dumps(prior)):
                data = base.copy()
                if len(missing) == 1:
                    with self.assertRaises(ValueError):
                        load_failed_decoder('sample', data)
                    continue
                load_failed_decoder('sample', data)
                data.update(explicit=True, short_decode=True)
                gen = generator()
                reports = [report(322), report(158), report(344, 'VALUES')]
                run(data, Mock(), gen, Mock(side_effect=[0, 30, 40, 80]), Mock(side_effect=reports))
                self.assertEqual(gen.call_args.args[2], 80)
                self.assertIn('No ternary', gen.call_args.args[0])
                replay(data, base.copy(), Mock(), Mock(side_effect=reports))

    def test_escape_pair_cases_preserve_prefix_and_escaped_close(self):
        values = dict(cases('decode'))
        self.assertEqual(values['ab' + chr(92) + chr(10),], 'ab')
        self.assertEqual(values[chr(92) + ']',], ']')

    def test_escape_pair_trial_replays_only_with_matching_prompt(self):
        base = dict(baseline='sample', model_digest='test', options={}, prior_seconds=50)
        reports = [report(322), report(158), report(344, 'VALUES')]
        original = dict(base, explicit=True)
        run(original, Mock(), generator(), Mock(side_effect=[0, 30, 40, 60]), Mock(side_effect=reports))
        trial = dict(base, escape_pairs=True)
        gen = generator()
        next(gen.side_effect)
        reuse_scan(original, trial, Mock(), gen, Mock(side_effect=[0, 40]), Mock(side_effect=reports))
        self.assertIn('iter(raw)', gen.call_args.args[0])
        self.assertEqual(trial['total_seconds'], 120)
        checked = base.copy()
        replay(trial, checked, Mock(), Mock(side_effect=reports))
        self.assertTrue(checked['verified'])
        trial['escape_pairs'] = False
        with self.assertRaisesRegex(ValueError, 'Invalid generation record'):
            replay(trial, base.copy(), Mock(), Mock(side_effect=reports))

    def test_retry_charges_decoder_and_reuses_only_matching_scan(self):
        base = dict(baseline='sample', model_digest='test', options={}, prior_seconds=50)
        reports = [report(322), report(158), report(344, 'VALUES')]
        original = dict(base, explicit=True)
        run(original, Mock(), generator(), Mock(side_effect=[0, 30, 40, 60]), Mock(side_effect=reports))
        prior = base.copy()
        reuse_scan(original, prior, Mock(), Mock(return_value=dict(reason='stop', raw='bad')),
                   Mock(side_effect=[0, 35]), Mock(return_value=report(322)))
        with patch.object(Path, 'read_text', return_value=json.dumps(prior)):
            data = base.copy()
            load_failed_decoder('fixture', data)
            gen = generator()
            next(gen.side_effect)
            reuse_scan(original, data, Mock(), gen, Mock(side_effect=[0, 65]), Mock(side_effect=reports))
            self.assertEqual(gen.call_args.args[0], NUMERIC)
            self.assertEqual(gen.call_args.args[2], 65)
            self.assertEqual(data['total_seconds'], 180)
            replay(data, base.copy(), Mock(), Mock(side_effect=reports))
            data['retry_seconds'] = 1
            with self.assertRaises(ValueError):
                replay(data, base.copy(), Mock(), Mock(side_effect=reports))

    def test_reuse_charges_saved_scanner_and_rechecks_before_generation(self):
        base = dict(baseline='sample', model_digest='test', options={}, prior_seconds=50)
        saved = dict(base, explicit=True)
        original = generator()
        original.side_effect = [next(original.side_effect), dict(reason='timeout')]
        run(saved, Mock(), original, Mock(side_effect=[0, 30, 40, 141]), Mock(return_value=report(322)))
        reports = [report(322), report(158), report(344, 'VALUES')]
        gen = generator()
        next(gen.side_effect)
        data = base.copy()
        self.assertTrue(reuse_scan(saved, data, Mock(), gen, Mock(side_effect=[1, 91]),
                                   Mock(side_effect=reports)))
        gen.assert_called_once()
        self.assertEqual(gen.call_args.args[0], SHORT_DECODE)
        self.assertEqual(gen.call_args.args[2], 100)
        self.assertEqual(data['total_seconds'], 170)
        replay(data, base.copy(), Mock(), Mock(side_effect=reports))
        saved['attempts'][0]['options'] = {}
        with self.assertRaises(ValueError):
            reuse_scan(saved, base.copy(), Mock(), gen, isolate=Mock())

    def test_explicit_prompts_are_separate_and_replayable(self):
        base = dict(baseline='sample', model_digest='test', options={}, prior_seconds=50)
        reports = [report(322), report(158), report(344, 'VALUES')]
        for explicit in (False, True):
            data = dict(base, explicit=explicit)
            run(data, Mock(), generator(), isolate=Mock(side_effect=reports))
            scan, decode = [item['prompt'] for item in data['attempts']]
            self.assertEqual('no message or arguments' in scan, explicit)
            self.assertEqual('Two tabs produce two spaces' in decode, explicit)
            self.assertNotIn('Two tabs', scan)
            copy = base.copy()
            replay(data, copy, Mock(), Mock(side_effect=reports))
            self.assertEqual(copy['explicit'], explicit)
            with self.assertRaises(ValueError):
                replay(dict(data, explicit=not explicit), base.copy(), Mock(), Mock(side_effect=reports))

    def test_offsets_and_escapes(self):
        scan = dict(cases('scan'))
        self.assertEqual(len(scan), 322)
        self.assertIsNone(scan['[]', -2])
        self.assertEqual(scan['(;AB[x][ab\\]][later])', 7], 12)
        decode = dict(cases('decode'))
        self.assertEqual(len(decode), 158)
        self.assertEqual(decode['\\' + chr(10),], '')
        self.assertEqual(decode[chr(10),], chr(10))
        self.assertIsNone(decode['x\\',])

    def test_failed_part_blocks_combination(self):
        for index in (0, 1):
            reports = [report(322), report(158)]
            reports[index] = report((322, 158)[index], first='0')
            isolate = Mock(side_effect=reports)
            data = dict(options={}, prior_seconds=50)
            self.assertFalse(run(data, Mock(), generator(), isolate=isolate))
            self.assertEqual(isolate.call_count, 2)
            self.assertNotIn('scores', data)
        with self.assertRaises(ValueError):
            assess('scan', report(321))

    def test_shared_budget_and_replay(self):
        base = dict(baseline='sample', model_digest='test', options={}, prior_seconds=50)
        reports = [report(322), report(158), report(344, 'VALUES')]
        data = base.copy()
        gen = generator()
        self.assertTrue(run(data, Mock(), gen, Mock(side_effect=[0, 60, 70, 140]), Mock(side_effect=reports)))
        self.assertEqual(gen.call_args.args[2], 70)
        copy = base.copy()
        replay(data, copy, Mock(), Mock(side_effect=reports))
        self.assertTrue(copy['verified'])
        data['attempts'][1]['scores']['correct'] = 5
        with self.assertRaises(ValueError):
            replay(data, base.copy(), Mock(), Mock(side_effect=reports))
