"""Offline SQLite incident triage. Return reviewed guidance, never run model text."""
import re

from .evaluate import CATALOG, MODEL

# Symptom, causal reasoning, evidence, recovery and exercise identifier.
CONTROLS = {
    'scope': ('permissions, read-only roles or spoofed tenant identity',
              'A client can forge a tenant filter. Bind the role and tenant outside the request.',
              'Attempt a foreign read, an override and a reader write. All must be denied.',
              'Revoke the affected session, inspect access logs and reissue only verified grants.',
              'identity_is_not_request_data'),
    'references': ('child rows link to another tenant or orphan parent IDs',
                   'Local parent IDs repeat. Both sides of the foreign key must include tenant.',
                   'Insert a key valid only in another tenant and run foreign_key_check.',
                   'Reject the import, quarantine invalid links and revalidate before retry.',
                   'contract_blocks_partial_and_invalid_rows'),
    'replay': ('duplicate submissions, uncertain commit acknowledgement or conflicting token reuse',
               'A scoped unique key plus payload equality distinguishes retries from conflicts.',
               'Replay identical and changed amounts. Expect one row and a conflict.',
               'Read the original receipt and retry only the same payload under the same key.',
               'identity_is_not_request_data'),
    'snapshot': ('related read queries see different commits during concurrent updates',
                 'Separate reads can span commits. A short WAL transaction pins one view.',
                 'Commit on a second connection between reads and compare totals in the first.',
                 'Discard the inconsistent report and regenerate all pages in one new snapshot.',
                 'stale_upgrade_must_restart'),
    'restart': ('stale read upgraded to write or SQLITE_BUSY_SNAPSHOT',
                'A superseded WAL snapshot cannot be promoted safely.',
                'Force an intervening commit and check the extended error and recomputed result.',
                'Rollback, begin immediate, reread and recompute with a bounded retry.',
                'stale_upgrade_must_restart'),
    'fifo': ('unfair lock acquisition, starvation or writer monopolizing the queue',
             'SQLite admits one writer. An application queue bounds overtaking inside one process.',
             'Compare worst per-writer lock and queue waits and verify all commits.',
             'Drain the queue before reverting scheduling and reconcile pending keys.',
             'fifo'),
    'cover': ('aggregate lookup fetches table rows for missing index columns',
              'Putting cents after tenant and order serves the grouped sum from the index.',
              'Check EXPLAIN QUERY PLAN for covering access and compare p95 and exact sums.',
              'Revert the extra index transactionally if write or latency budgets regress.',
              'report'),
    'aggregate': ('join fanout multiplies totals across independent one-to-many children',
                  'Each child row pairs with every matching sibling. Sum each relation separately.',
                  'Compare multi-line, multi-payment and empty orders with independent sums.',
                  'Withdraw the faulty report and regenerate from unchanged source rows.',
                  'balances.sql'),
    'expand': ('online resumable backfill while legacy writers omit a new field',
               'A nullable field and compatibility trigger keep old named inserts working.',
               'Interrupt a batch, count missing values and compare the payment manifest.',
               'Keep compatibility active and resume committed batches from remaining nulls.',
               'currency'),
    'contract': ('finish migration with strict constraints, reject null but retain legacy defaults',
                 'A default handles omitted values. NOT NULL also rejects explicit nulls.',
                 'Check zero missing values, reject nulls and verify an old client insert.',
                 'Rollback the rebuild before publication or repair forward after commit.',
                 'currency'),
    'restore': ('lost or corrupt database requiring a clean copy from backup',
                'An independent destination preserves the damaged original for investigation.',
                'Check integrity, foreign keys and a separately generated manifest on reopen.',
                'Discard failed candidates and restore a verified base to a new target.',
                'recovery'),
    'journal': ('point-in-time cutoff or ordered replay after a backup',
                'A snapshot lacks later commits. Contiguous external receipts identify the boundary.',
                'Compare the expected prefix hash and reject gaps, later rows and altered amounts.',
                'Rebuild from the base through the last requested good sequence only.',
                'recovery'),
    'reverse': ('downgrade a committed index release with its schema version',
                'Rollback cannot undo committed DDL. Use an inverse schema transaction.',
                'Check version, index list and receipt manifest after reopening.',
                'Remove only the released index and restore the old version in one transaction.',
                'migration'),
    'abort': ('cancel or interrupt uncommitted work',
              'One explicit transaction prevents a partially applied unit from becoming visible.',
              'Verify the interrupt and compare all prior committed receipts after rollback.',
              'Rollback outstanding changes and reconcile committed units before resuming.',
              'cancel_import_preserves_previous_commit'),
}


# Strong SQLite indicators only. Ambiguous or unsupported input gets no plan.
INDICATORS = {
    'scope': r'read.only|permission|spoof|unauthori[sz]ed|impersonat|forg(e|ed|ing) .*(tenant|scope)',
    'references': r'foreign.key|orphan|wrong parent|cross.tenant (link|reference)|parent (key|row|id)',
    'replay': r'idempoten|duplicate (payment|request|charge|receipt|submission)|reus.*(token|request.key)|lost (ack|response)',
    'snapshot': r'read skew|repeatable read|inconsistent (read|page)|different (commits|snapshots)|consistent (view|read|snapshot)',
    'restart': r'busy_snapshot|stale (reader|transaction|snapshot)|upgrade.*(writer|write lock)',
    'fifo': r'starv|unfair|monopol|overtak|queue jump',
    'cover': r'table (fetch|lookup|visit)|heap (fetch|lookup|visit)|covering index|non.covering',
    'aggregate': r'fan.out|fanout|cartesian|double.count|multipli.*(sum|total|amount|line|join)|join.*(inflate|multipl)',
    'expand': r'backfill|resumable (conversion|migration)|online (column|expansion)',
    'contract': r'explicit null|enforce not null|finali[sz]e.*constraint|strict default',
    'restore': r'corrupt (primary|file|database|page)|damaged (primary|file|database|page)|lost database|restore.*backup',
    'journal': r'point.in.time|cutoff|cut.off|through (sequence|receipt|commit)|replay.*(journal|receipt)',
    'reverse': r'downgrade|revert.*index|reverse.*index|undo.*index',
    'abort': r'cancel.*(import|write|batch|transaction)|interrupt.*(batch|transaction)|abort.*uncommitted',
}


def diagnose(brief):
    if not isinstance(brief, str) or not 1 <= len(brief) <= 2000:
        return []
    labels = [k for k, pattern in INDICATORS.items() if re.search(pattern, brief, re.I)]
    return guidance(labels) if len(labels) == 2 else []


def advise(client, brief, seed):
    choices = '\n'.join(f'{key}: {fields[0]}' for key, fields in CONTROLS.items())
    prompt = (f'Match each of two SQLite problems to its most specific symptom label.\n{choices}\n'
              f'Problems:\n{brief}\nReply with just two distinct labels separated by a space.')
    reply = client.chat(model=MODEL, messages=[dict(role='user', content=prompt)],
                        options=dict(temperature=0, seed=seed, num_predict=24, num_ctx=4096))
    labels = reply.message.content.lower().replace(',', ' ').split()
    if len(labels) != 2 or len(set(labels)) != 2 or not set(labels) <= CONTROLS.keys():
        return [], reply
    return guidance(labels), reply


def guidance(labels):
    return [dict(label=k, action=CATALOG[k], reason=CONTROLS[k][1], evidence=CONTROLS[k][2],
                 recovery=CONTROLS[k][3], drill=CONTROLS[k][4]) for k in labels]


if __name__ == '__main__':
    print('Offline SQLite review only. Describe two symptoms using synthetic details.')
    result = diagnose(input('Brief> '))
    if not result:
        print('No unambiguous pair. Review manually. Nothing executed.')
    for control in result:
        print()
        for field in ('action', 'reason', 'evidence', 'recovery', 'drill'):
            print(field.title(), '-', control[field])
