from unittest import TestCase

from core.security import ActorContext, ensure_farm_scope, resolve_farm_scope, role_allows


class SecurityCoreTests(TestCase):
    def test_role_allows_hierarchy(self):
        self.assertTrue(role_allows('admin', ('viewer',)))
        self.assertTrue(role_allows('manager', ('manager', 'admin')))
        self.assertFalse(role_allows('viewer', ('manager', 'admin')))

    def test_ensure_farm_scope_blocks_mismatch(self):
        actor = ActorContext(actor_id='u1', role='manager', farm_id='farm-a')
        with self.assertRaises(PermissionError):
            ensure_farm_scope(actor, 'farm-b', auth_enabled=True)

    def test_resolve_farm_scope_for_non_admin(self):
        actor = ActorContext(actor_id='u1', role='viewer', farm_id='farm-a')
        self.assertEqual(resolve_farm_scope(actor, None, auth_enabled=True), 'farm-a')
        self.assertEqual(resolve_farm_scope(actor, 'farm-a', auth_enabled=True), 'farm-a')
        with self.assertRaises(PermissionError):
            resolve_farm_scope(actor, 'farm-b', auth_enabled=True)

    def test_auth_disabled_passthrough(self):
        actor = ActorContext(actor_id='u1', role='viewer', farm_id=None)
        ensure_farm_scope(actor, 'any-farm', auth_enabled=False)
        self.assertEqual(resolve_farm_scope(actor, 'any-farm', auth_enabled=False), 'any-farm')
