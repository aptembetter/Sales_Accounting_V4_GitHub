from accounts import ROLES, PAGES, authenticate, can_exchange
from support import IsolatedDB

class AccountCases(IsolatedDB):
    def test_authentication(self):
        for role in ROLES:
            with self.subTest(role=role):
                self.assertEqual(authenticate(self.store.con, role, 'Demo-'+role), role)
                self.assertIsNone(authenticate(self.store.con, role, 'wrong'))
        self.assertIsNone(authenticate(self.store.con, 'unknown', 'wrong'))

    def test_exchange_permissions(self):
        for role in ROLES:
            for kind in ('json','products','buyers','rules','txt'):
                self.assertEqual(can_exchange(role, kind), role=='admin' or (role=='accountant' and kind=='txt'))
                self.assertEqual(can_exchange(role, kind, True), role=='admin')
