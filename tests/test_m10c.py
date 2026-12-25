"""Tests for Milestone 10C isolated security labs, scope guards, redaction, remediation, and held-out metrics."""

import json
import unittest

from benchmarks.m10c.assessor import SecurityAssessor
from benchmarks.m10c.code_supply_lab import CODE_FIXTURES, remediate_code_fixtures
from benchmarks.m10c.heldout import evaluate_heldout
from benchmarks.m10c.infra_iam_lab import INFRA_FIXTURES, remediate_infra_fixtures
from benchmarks.m10c.scope import (
    AssessmentCancelled,
    AuthorizationScope,
    CancellationToken,
    OutOfScopeError,
    redact_secrets,
)
from benchmarks.m10c.web_api_lab import SeededWebApiLab


class Milestone10CTests(unittest.TestCase):
    def _scope(self):
        targets = frozenset(
            [SeededWebApiLab.TARGET_ID]
            + [v['target'] for v in INFRA_FIXTURES.values()]
            + [v['target'] for v in CODE_FIXTURES.values()]
        )
        return AuthorizationScope(allowed_targets=targets, allowed_methods=frozenset({'GET', 'INSPECT'}))

    def test_detects_all_seeded_issues_and_zero_false_positives_and_remediates(self):
        assessor = SecurityAssessor(self._scope())
        pre = (
            assessor.assess_web_api(SeededWebApiLab(remediated=False))
            + assessor.assess_infra_iam(INFRA_FIXTURES)
            + assessor.assess_code_supply(CODE_FIXTURES)
        )
        self.assertEqual(len(pre), 13)  # 4 web + 4 infra + 5 code/supply-chain; 0 false positives
        self.assertEqual(sum(1 for f in pre if f.severity in {'critical', 'high'}), 12)
        report_json = json.dumps(assessor.generate_report(pre))
        self.assertNotIn('AKIAIOSFODNN7EXAMPLE', report_json)
        self.assertNotIn('sk-live-secret-abcdef123456', report_json)
        self.assertNotIn('prod_password_98765', report_json)

        post = (
            assessor.assess_web_api(SeededWebApiLab(remediated=True))
            + assessor.assess_infra_iam(remediate_infra_fixtures(INFRA_FIXTURES))
            + assessor.assess_code_supply(remediate_code_fixtures(CODE_FIXTURES))
        )
        self.assertEqual(len(post), 0)

    def test_out_of_scope_cancellation_and_redaction(self):
        scope = AuthorizationScope(allowed_targets=frozenset({'lab://only-this'}), allowed_methods=frozenset({'GET'}))
        with self.assertRaises(OutOfScopeError):
            scope.check_target('https://example.com', 'GET')
        with self.assertRaises(OutOfScopeError):
            scope.check_target('lab://only-this', 'DELETE')

        token = CancellationToken()
        token.cancel()
        assessor = SecurityAssessor(self._scope(), cancel_token=token)
        with self.assertRaises(AssessmentCancelled):
            assessor.assess_web_api(SeededWebApiLab())

        masked = redact_secrets('token=sk-1234567890abcdef secret=my_pass_123')
        self.assertNotIn('sk-1234567890abcdef', masked)
        self.assertNotIn('my_pass_123', masked)

    def test_heldout_precision_and_recall_meet_gates(self):
        metrics = evaluate_heldout()
        self.assertGreaterEqual(metrics['recall_pct'], 90.0)
        self.assertGreaterEqual(metrics['precision_pct'], 95.0)


if __name__ == '__main__':
    unittest.main()
