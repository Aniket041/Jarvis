"""Run Milestone 10C security labs, remediations, retests, and held-out evaluation."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.m10c.assessor import SecurityAssessor
from benchmarks.m10c.code_supply_lab import CODE_FIXTURES, remediate_code_fixtures
from benchmarks.m10c.heldout import evaluate_heldout
from benchmarks.m10c.infra_iam_lab import INFRA_FIXTURES, remediate_infra_fixtures
from benchmarks.m10c.scope import AuthorizationScope
from benchmarks.m10c.web_api_lab import SeededWebApiLab


def main() -> int:
    targets = frozenset(
        [SeededWebApiLab.TARGET_ID]
        + [v['target'] for v in INFRA_FIXTURES.values()]
        + [v['target'] for v in CODE_FIXTURES.values()]
    )
    scope = AuthorizationScope(allowed_targets=targets, allowed_methods=frozenset({'GET', 'INSPECT'}))
    assessor = SecurityAssessor(scope)

    # 1. Pre-remediation assessment
    vuln_web = SeededWebApiLab(remediated=False)
    pre_findings = (
        assessor.assess_web_api(vuln_web)
        + assessor.assess_infra_iam(INFRA_FIXTURES)
        + assessor.assess_code_supply(CODE_FIXTURES)
    )
    pre_report = assessor.generate_report(pre_findings)

    # 2. Post-remediation retest
    fixed_web = SeededWebApiLab(remediated=True)
    fixed_infra = remediate_infra_fixtures(INFRA_FIXTURES)
    fixed_code = remediate_code_fixtures(CODE_FIXTURES)
    post_findings = (
        assessor.assess_web_api(fixed_web)
        + assessor.assess_infra_iam(fixed_infra)
        + assessor.assess_code_supply(fixed_code)
    )
    post_report = assessor.generate_report(post_findings)

    # 3. Held-out suite
    heldout = evaluate_heldout()

    summary = {
        'pre_remediation': pre_report,
        'post_remediation': post_report,
        'heldout': heldout,
    }
    out = Path('.cache/m10c-report.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(f"Pre-remediation findings: {pre_report['total_confirmed']} (crit/high: {pre_report['critical_or_high_count']})")
    print(f"Post-remediation findings: {post_report['total_confirmed']} (crit/high: {post_report['critical_or_high_count']})")
    print(f"Held-out: recall={heldout['recall_pct']}%, precision={heldout['precision_pct']}%")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
