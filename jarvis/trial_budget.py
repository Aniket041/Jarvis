"""Synthetic trial accounting in integer microcredits. No provider credentials."""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3


class BudgetError(ValueError):
    pass


class TrialUnavailable(ConnectionError):
    """Provider outage, missing credentials or rate limiting. Never retry."""


@dataclass(frozen=True)
class Quote:
    provider: str
    input_limit: int
    output_limit: int
    input_rate: int
    output_rate: int

    def cost(self, inputs, outputs):
        for value, limit, rate in [(inputs, self.input_limit, self.input_rate),
                                   (outputs, self.output_limit, self.output_rate)]:
            if (type(value) is not int or type(limit) is not int or type(rate) is not int
                    or limit <= 0 or rate <= 0 or not 0 <= value <= limit):
                raise BudgetError('Unknown pricing or invalid trial usage.')
        return inputs * self.input_rate + outputs * self.output_rate


@dataclass(frozen=True)
class TrialReply:
    content: str
    inputs: int
    outputs: int


@dataclass(frozen=True)
class TrialBudget:
    path: Path
    provider: str
    per_request: int = 0
    daily: int = 0

    def reserve(self, quote: Quote):
        if (not self.path.is_absolute() or self.path.is_symlink()
                or not isinstance(quote, Quote) or not self.provider or quote.provider != self.provider
                or type(self.per_request) is not int or type(self.daily) is not int
                or not 0 < self.daily < 2**63):
            raise BudgetError('No approved trial budget or provider quote.')
        maximum = quote.cost(quote.input_limit, quote.output_limit)
        if maximum > self.per_request:
            raise BudgetError('Request ceiling exceeded.')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("""CREATE TABLE IF NOT EXISTS trials (
                id INTEGER PRIMARY KEY, provider TEXT, day TEXT, cost INTEGER,
                inputs INTEGER, outputs INTEGER)""")
            db.execute('CREATE INDEX IF NOT EXISTS trial_day ON trials(provider,day)')
            day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
            used = db.execute('SELECT coalesce(sum(cost),0) FROM trials WHERE provider=? AND day=?',
                              (self.provider, day)).fetchone()[0]
            if used + maximum > self.daily:
                raise BudgetError('Daily ceiling exceeded.')
            return db.execute('INSERT INTO trials(provider,day,cost) VALUES(?,?,?)',
                              (self.provider, day, maximum)).lastrowid

    def settle(self, ident, quote, reply):
        if not isinstance(reply, TrialReply):
            raise BudgetError('Missing usage. Full reservation retained.')
        actual = quote.cost(reply.inputs, reply.outputs)
        with closing(sqlite3.connect(self.path)) as db, db:
            changed = db.execute("""UPDATE trials SET cost=?, inputs=?, outputs=?
                WHERE id=? AND provider=? AND inputs IS NULL AND cost>=?""",
                (actual, reply.inputs, reply.outputs, ident, self.provider, actual))
            if changed.rowcount != 1:
                raise BudgetError('Invalid or already settled reservation.')
