from itertools import product
from unittest import TestCase
from unittest.mock import Mock, patch

from benchmarks.m10b.relationship_trial import unsupported
from benchmarks.m10b.verify_relationships import check
from jarvis.desktop import respond
from jarvis.relationship_design import Design, recommend, verify


class RelationshipDesignTests(TestCase):
    def test_all_combinations_against_behavior_oracle(self):
        for width, optional, shared, late in product((1, 2, 3), (False, True),
                                                       (False, True), (False, True)):
            with self.subTest(width=width, optional=optional, shared=shared, late=late):
                cols = ','.join(['zone', 'number', 'stamp'][:width])
                design = Design.parse('source.' + cols, 'target.' + cols, 'org',
                                      'optional' if optional else 'required',
                                      'many' if shared else 'unique',
                                      'deferred' if late else 'immediate')
                verify(design)
                self.assertTrue(check(design, (optional, shared, late), 4385))

    def test_unsupported_shapes_never_open_database(self):
        with patch('jarvis.relationship_design.sqlite3.connect') as connect:
            for spec in ('x.a y.a,b', 'x.a,A y.b,c', 'x.a,b y.id,Id', 'x.a X.id',
                         'x.a,b,c,d y.i,j,k,l', 'x.a, y.i,j', 'x.a;DROP y.id',
                         'x.org y.id', 'x.id y.ORG', 'x.id sqlite_master.id'):
                reply = recommend((spec + ' org required many immediate').split())
                self.assertNotIn('CREATE TABLE', reply)
            for policy in ('unknown many immediate', 'optional many cascade',
                           'optional partial deferred', 'required many immediate delete'):
                self.assertNotIn('CREATE TABLE', recommend(('x.k y.id org ' + policy).split()))
            connect.assert_not_called()

    def test_prompt_screen(self):
        for brief in ['cascade changes', 'erase orphans', 'partial composite IDs',
                      'cross-tenant access', 'set null', 'remove dependents']:
            self.assertTrue(unsupported(dict(link=['a.x', 'b.x', 't'], brief=brief)))
        self.assertTrue(unsupported(dict(link=['a.id', 'A.pid', 't'], brief='recursive')))
        self.assertFalse(unsupported(dict(link=['a.x', 'b.y', 't'], brief='Simple membership')))

    def test_oracle_rejects_wrong_timing_and_nullability(self):
        design = Design.parse('a.x,y', 'b.x,y', 'org', 'optional', 'many', 'deferred')
        for wrong in ((True, True, False), (False, True, True), (True, False, True)):
            self.assertFalse(check(design, wrong, 143))

    def test_verification_failure_hides_design(self):
        with patch('jarvis.relationship_design.verify', side_effect=RuntimeError):
            result = recommend('x.a y.b org required unique immediate'.split())
            self.assertNotIn('CREATE TABLE', result)

    def test_desktop_optional_composite(self):
        session = Mock()
        text = '/db design jobs.site,unit machines.site,id tenant optional many deferred'
        result = respond(session, text, Mock())
        for fragment in ('CHECK', 'DEFERRABLE INITIALLY DEFERRED', 'Roll back', 'may be absent'):
            self.assertIn(fragment, result)
        self.assertEqual(session.method_calls, [])
