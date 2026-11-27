"""Eco-Agent 裝置綁定鏈（context 文件 §4.4.2，端點①–⑤）的 API 測試。

Supabase PostgREST 以記憶體假表取代（FakeSupabase），asyncpg pool 以 FakePool 取代，
因此不需連線真實資料庫即可驗證端點行為與狀態轉移；SQL 層語意（partial unique index、
ON CONFLICT 勝出規則、印表機差分）不在本檔範圍，需對真實 DB 另行驗證。
"""
import unittest
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from modules.eco_agent import auth as agent_auth
from modules.eco_agent import router as agent_router
from modules.eco_sensing_app.app_auth.service import get_current_employee

EMPLOYEE_ID = UUID('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa')
OTHER_EMPLOYEE_ID = UUID('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb')
DEVICE_UUID = '11111111-2222-4333-8444-555555555555'


def _parse_ts(value):
    return datetime.fromisoformat(str(value).replace('Z', '+00:00'))


def _compare(actual, op, expected):
    if op == 'eq':
        return str(actual) == expected
    if op == 'is':
        return actual is None if expected == 'null' else str(actual).lower() == expected
    if actual is None:
        return False
    if op in ('gt', 'lt'):
        a, e = _parse_ts(actual), _parse_ts(expected)
        return a > e if op == 'gt' else a < e
    raise AssertionError(f'unsupported PostgREST operator: {op}')


class FakeSupabase:
    """模擬 db.supabase.request_supabase 用到的 PostgREST 子集（eq/is/gt/lt 過濾、
    merge-duplicates upsert、PATCH 回傳受影響列）。"""

    def __init__(self):
        self.tables: dict[str, list[dict]] = {}
        self.fail_on: tuple[str, str] | None = None  # (method, table)：模擬 Supabase 失敗

    def _matches(self, row, params):
        for key, raw in (params or {}).items():
            if key in ('select', 'limit', 'order'):
                continue
            op, _, expected = raw.partition('.')
            if not _compare(row.get(key), op, expected):
                return False
        return True

    def __call__(self, method, table, *, params=None, json=None, prefer=None):
        if self.fail_on == (method, table):
            raise agent_router.HTTPException(status_code=502, detail='simulated supabase failure')
        rows = self.tables.setdefault(table, [])
        now = datetime.now(timezone.utc).isoformat()
        if method == 'GET':
            found = [dict(r) for r in rows if self._matches(r, params)]
            select = (params or {}).get('select', '*')
            if select != '*':
                columns = select.split(',')
                found = [{c: r.get(c) for c in columns} for r in found]
            limit = (params or {}).get('limit')
            return found[: int(limit)] if limit else found
        if method == 'POST':
            record = dict(json)
            if prefer and 'merge-duplicates' in prefer:
                for r in rows:
                    if r.get('id') == record.get('id'):
                        r.update(record)
                        return [dict(r)]
            record.setdefault('id', str(uuid.uuid4()))
            record.setdefault('created_at', now)
            rows.append(record)
            return [dict(record)]
        if method == 'PATCH':
            updated = []
            for r in rows:
                if self._matches(r, params):
                    r.update(json)
                    updated.append(dict(r))
            return updated if prefer and 'return=representation' in prefer else None
        raise AssertionError(f'unsupported method: {method}')

    def rows(self, table, **filters):
        return [r for r in self.tables.get(table, []) if all(str(r.get(k)) == str(v) for k, v in filters.items())]


class _FakeConn:
    async def execute(self, *args):
        return 'INSERT 0 1'

    async def fetchval(self, *args):
        return None

    async def fetchrow(self, *args):
        return None

    @asynccontextmanager
    async def transaction(self):
        yield


class _FakePool:
    @asynccontextmanager
    async def acquire(self):
        yield _FakeConn()


class AgentBindingTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeSupabase()
        patcher = mock.patch.object(agent_auth, 'request_supabase', self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        pool_patcher = mock.patch.object(agent_router, 'get_pool', lambda: _FakePool())
        pool_patcher.start()
        self.addCleanup(pool_patcher.stop)
        agent_auth._pending_refresh_delivery.clear()

        app = FastAPI()
        app.include_router(agent_router.router)
        self.app = app
        self.client = TestClient(app)
        self.employee_id = EMPLOYEE_ID
        app.dependency_overrides[get_current_employee] = lambda: self.employee_id
        self.addCleanup(app.dependency_overrides.clear)

    # ---- helpers ---------------------------------------------------------

    def _request_code(self, device_uuid=DEVICE_UUID):
        resp = self.client.post('/api/agent/binding-code', json={'device_uuid': device_uuid})
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def _bind(self, code):
        return self.client.post('/api/agent/bind', json={'code': code},
                                headers={'Authorization': 'Bearer app-token'})

    def _poll(self, code, secret):
        return self.client.get(f'/api/agent/binding-code/{code}/token',
                               headers={'X-Device-Secret': secret})

    def _full_bind(self, device_uuid=DEVICE_UUID):
        bc = self._request_code(device_uuid)
        self.assertEqual(self._bind(bc['code']).status_code, 200)
        tokens = self._poll(bc['code'], bc['device_secret']).json()
        self.assertEqual(tokens['status'], 'consumed')
        return bc, tokens

    def _upload(self, tokens, events=None):
        return self.client.post(
            '/api/agent/digital-usage/batch',
            headers={'Authorization': f"Bearer {tokens['access_token']}"},
            json={'id_token': tokens['id_token'], 'events': events or []},
        )

    def _expire(self, code):
        row = self.db.rows('binding_code', code=code)[0]
        row['expires_at'] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()

    # ---- ① 索取綁定碼 -------------------------------------------------------

    def test_binding_code_upserts_device_and_reuses_pending_row(self):
        first = self._request_code()
        second = self._request_code()

        self.assertEqual(len(self.db.rows('device', id=DEVICE_UUID)), 1)
        pending = self.db.rows('binding_code', device_id=DEVICE_UUID, status='pending')
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]['code'], second['code'])
        self.assertNotEqual(first['code'], second['code'])
        self.assertNotIn('device_secret', pending[0])  # 只存 hash

    def test_binding_code_rejects_non_uuid(self):
        resp = self.client.post('/api/agent/binding-code', json={'device_uuid': 'not-a-uuid'})
        self.assertEqual(resp.status_code, 422)

    # ---- ② App 核銷 ---------------------------------------------------------

    def test_bind_consumes_code_with_employee_from_token(self):
        bc = self._request_code()
        resp = self._bind(bc['code'])

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'status': 'consumed'})
        code_row = self.db.rows('binding_code', code=bc['code'])[0]
        self.assertEqual(code_row['status'], 'consumed')
        self.assertEqual(code_row['employee_id'], str(EMPLOYEE_ID))
        binding = self.db.rows('device_binding', id=code_row['device_binding_id'])[0]
        self.assertEqual(binding['employee_id'], str(EMPLOYEE_ID))
        self.assertEqual(binding['device_id'], DEVICE_UUID)
        self.assertEqual(binding['status'], 'active')

    def test_bind_ignores_employee_id_in_body(self):
        bc = self._request_code()
        resp = self.client.post('/api/agent/bind',
                                json={'code': bc['code'], 'employee_id': str(OTHER_EMPLOYEE_ID)},
                                headers={'Authorization': 'Bearer app-token'})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.db.rows('device_binding')[0]['employee_id'], str(EMPLOYEE_ID))

    def test_bind_replay_is_rejected(self):
        bc = self._request_code()
        self.assertEqual(self._bind(bc['code']).status_code, 200)

        self.assertEqual(self._bind(bc['code']).status_code, 404)
        self.assertEqual(len(self.db.rows('device_binding')), 1)

    def test_bind_unknown_or_expired_code_is_rejected(self):
        self.assertEqual(self._bind('no-such-code').status_code, 404)

        bc = self._request_code()
        self._expire(bc['code'])
        self.assertEqual(self._bind(bc['code']).status_code, 404)
        self.assertEqual(self.db.rows('device_binding'), [])

    def test_bind_loses_race_when_code_consumed_after_read(self):
        """兩個 ② 同時讀到 pending：只有搶到條件式核銷的那個能建 device_binding（第 2 點）。"""
        bc = self._request_code()
        stale_row = dict(self.db.rows('binding_code', code=bc['code'])[0])
        self.assertEqual(self._bind(bc['code']).status_code, 200)

        with mock.patch.object(agent_router, 'find_binding_code', lambda code: dict(stale_row)):
            resp = self._bind(bc['code'])

        self.assertEqual(resp.status_code, 404)
        self.assertEqual(len(self.db.rows('device_binding')), 1)

    def test_bind_rolls_back_claim_when_binding_creation_fails(self):
        bc = self._request_code()
        self.db.fail_on = ('POST', 'device_binding')

        resp = self._bind(bc['code'])

        self.assertEqual(resp.status_code, 502)
        code_row = self.db.rows('binding_code', code=bc['code'])[0]
        self.assertEqual(code_row['status'], 'pending')
        self.assertIsNone(code_row['employee_id'])
        self.db.fail_on = None
        self.assertEqual(self._bind(bc['code']).status_code, 200)

    def test_rebind_revokes_previous_active_binding_for_device(self):
        """同一台裝置重綁：舊 device_binding 改 revoked，舊 token 失效（第 3 點）。"""
        _, old_tokens = self._full_bind()
        self.employee_id = OTHER_EMPLOYEE_ID
        _, new_tokens = self._full_bind()

        active = self.db.rows('device_binding', device_id=DEVICE_UUID, status='active')
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]['employee_id'], str(OTHER_EMPLOYEE_ID))
        revoked = self.db.rows('device_binding', device_id=DEVICE_UUID, status='revoked')
        self.assertEqual(len(revoked), 1)
        self.assertIsNotNone(revoked[0]['revoked_at'])

        self.assertEqual(self._upload(old_tokens).status_code, 403)
        refresh = self.client.post('/api/agent/token/refresh',
                                   json={'refresh_token': old_tokens['refresh_token']})
        self.assertEqual(refresh.status_code, 401)
        self.assertEqual(self._upload(new_tokens).status_code, 200)

    def test_rebind_does_not_touch_other_devices(self):
        _, other_tokens = self._full_bind(device_uuid='99999999-2222-4333-8444-555555555555')
        self._full_bind()
        self._full_bind()

        self.assertEqual(self._upload(other_tokens).status_code, 200)
        self.assertEqual(len(self.db.rows('device_binding', status='active')), 2)

    # ---- ③ 輪詢領 token -----------------------------------------------------

    def test_poll_pending_then_consumed(self):
        bc = self._request_code()
        pending = self._poll(bc['code'], bc['device_secret'])
        self.assertEqual(pending.status_code, 200)
        self.assertEqual(pending.json()['status'], 'pending')
        self.assertIsNone(pending.json()['access_token'])

        self._bind(bc['code'])
        consumed = self._poll(bc['code'], bc['device_secret']).json()

        self.assertEqual(consumed['status'], 'consumed')
        self.assertEqual(consumed['expires_in'], agent_auth.AGENT_ACCESS_TOKEN_EXPIRE_SECONDS)
        binding = self.db.rows('device_binding')[0]
        self.assertEqual(consumed['id_token'], binding['id_token'])
        self.assertEqual(binding['refresh_token_hash'],
                         agent_auth.hash_agent_refresh_token(consumed['refresh_token']))

    def test_poll_rejects_wrong_device_secret(self):
        bc = self._request_code()
        self.assertEqual(self._poll(bc['code'], 'wrong').status_code, 401)

    def test_poll_repeat_within_grace_returns_same_refresh_token(self):
        bc = self._request_code()
        self._bind(bc['code'])
        first = self._poll(bc['code'], bc['device_secret']).json()
        second = self._poll(bc['code'], bc['device_secret']).json()

        self.assertEqual(first['refresh_token'], second['refresh_token'])
        self.assertEqual(len(self.db.rows('device_binding')), 1)

    def test_poll_consumed_without_binding_link_reports_pending(self):
        """② 核銷與回填 device_binding_id 之間的空窗：③ 不得 500，應回 pending 讓 Agent 續輪詢。"""
        bc = self._request_code()
        row = self.db.rows('binding_code', code=bc['code'])[0]
        row.update({'status': 'consumed', 'employee_id': str(EMPLOYEE_ID), 'device_binding_id': None})

        resp = self._poll(bc['code'], bc['device_secret'])

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'pending')

    def test_poll_expired_code_is_rejected(self):
        bc = self._request_code()
        self._expire(bc['code'])
        self.assertEqual(self._poll(bc['code'], bc['device_secret']).status_code, 404)

    # ---- ④ 換發 / ⑤ 撤銷 / 上傳 -----------------------------------------------

    def test_refresh_issues_access_token(self):
        _, tokens = self._full_bind()
        resp = self.client.post('/api/agent/token/refresh', json={'refresh_token': tokens['refresh_token']})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._upload({**tokens, 'access_token': resp.json()['access_token']}).status_code, 200)
        bad = self.client.post('/api/agent/token/refresh', json={'refresh_token': 'bad'})
        self.assertEqual(bad.status_code, 401)

    def _revoke(self, binding_id):
        return self.client.post(f'/api/agent/device-bindings/{binding_id}/revoke',
                                headers={'Authorization': 'Bearer app-token'})

    def _assert_tokens_dead(self, tokens):
        self.assertEqual(self._upload(tokens).status_code, 403)
        refresh = self.client.post('/api/agent/token/refresh', json={'refresh_token': tokens['refresh_token']})
        self.assertEqual(refresh.status_code, 401)

    def test_owner_revoke_blocks_upload_and_refresh(self):
        _, tokens = self._full_bind()
        binding_id = self.db.rows('device_binding')[0]['id']

        resp = self._revoke(binding_id)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'revoked': True})
        self.assertEqual(self._revoke(binding_id).json(), {'revoked': False})
        self._assert_tokens_dead(tokens)

    def test_revoke_other_employees_binding_is_not_found(self):
        """⑤ 現階段僅限本人（第 5 點）：他人的綁定回 404，且綁定維持 active。"""
        _, tokens = self._full_bind()
        binding_id = self.db.rows('device_binding')[0]['id']
        self.employee_id = OTHER_EMPLOYEE_ID

        self.assertEqual(self._revoke(binding_id).status_code, 404)
        self.assertEqual(self._revoke(uuid.uuid4()).status_code, 404)
        self.assertEqual(self.db.rows('device_binding')[0]['status'], 'active')
        self.assertEqual(self._upload(tokens).status_code, 200)

    def test_revoke_requires_app_bearer(self):
        self._full_bind()
        binding_id = self.db.rows('device_binding')[0]['id']
        self.app.dependency_overrides.pop(get_current_employee)

        resp = self.client.post(f'/api/agent/device-bindings/{binding_id}/revoke')

        self.assertEqual(resp.status_code, 401)
        self.assertEqual(self.db.rows('device_binding')[0]['status'], 'active')

    def test_list_device_bindings_returns_own_without_credentials(self):
        self._full_bind()
        self._full_bind()  # 重綁同一台：舊的 revoked、新的 active
        self.employee_id = OTHER_EMPLOYEE_ID
        self._full_bind(device_uuid='99999999-2222-4333-8444-555555555555')
        self.employee_id = EMPLOYEE_ID

        resp = self.client.get('/api/agent/device-bindings', headers={'Authorization': 'Bearer app-token'})

        self.assertEqual(resp.status_code, 200)
        items = resp.json()
        self.assertEqual(sorted(i['status'] for i in items), ['active', 'revoked'])
        self.assertTrue(all(i['device_id'] == DEVICE_UUID for i in items))
        for item in items:
            self.assertEqual(set(item), {'id', 'device_id', 'status', 'bound_at', 'last_seen', 'revoked_at'})

    # ---- 員工端解綁（第 4 點）------------------------------------------------

    def test_unbind_revokes_the_calling_device_only(self):
        _, other_tokens = self._full_bind(device_uuid='99999999-2222-4333-8444-555555555555')
        _, tokens = self._full_bind()

        resp = self.client.post('/api/agent/unbind', headers={'Authorization': f"Bearer {tokens['access_token']}"})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'revoked': True})
        self._assert_tokens_dead(tokens)
        self.assertEqual(self._upload(other_tokens).status_code, 200)

    def test_unbind_after_revoke_returns_403(self):
        _, tokens = self._full_bind()
        headers = {'Authorization': f"Bearer {tokens['access_token']}"}
        self.client.post('/api/agent/unbind', headers=headers)

        self.assertEqual(self.client.post('/api/agent/unbind', headers=headers).status_code, 403)

    def test_unbind_rejects_app_token_and_missing_bearer(self):
        self._full_bind()
        self.assertEqual(self.client.post('/api/agent/unbind').status_code, 401)
        app_like = self.client.post('/api/agent/unbind', headers={'Authorization': 'Bearer app-token'})
        self.assertEqual(app_like.status_code, 401)
        self.assertEqual(self.db.rows('device_binding')[0]['status'], 'active')

    def test_unbound_device_can_bind_again(self):
        _, tokens = self._full_bind()
        self.client.post('/api/agent/unbind', headers={'Authorization': f"Bearer {tokens['access_token']}"})

        _, new_tokens = self._full_bind()

        self.assertEqual(self._upload(new_tokens).status_code, 200)
        self.assertEqual(len(self.db.rows('device_binding', device_id=DEVICE_UUID, status='active')), 1)

    def test_upload_requires_matching_id_token_and_bearer(self):
        _, tokens = self._full_bind()
        event = {
            'event_id': f"{tokens['id_token']}|2026-11-27|computer",
            'path_type': 'computer',
            'usage_date': '2026-11-27',
            'collected_at': '2026-11-27T03:16:29.123456789Z',
            'pc_active_hours': 0.5,
            'pc_idle_hours': 0.1,
            'pc_avg_cpu_util': 12.3,
        }

        ok = self._upload(tokens, [event])
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json(), {'accepted': 1})
        self.assertEqual(self._upload({**tokens, 'id_token': 'other'}).status_code, 401)
        no_bearer = self.client.post('/api/agent/digital-usage/batch',
                                     json={'id_token': tokens['id_token'], 'events': []})
        self.assertEqual(no_bearer.status_code, 401)


if __name__ == '__main__':
    unittest.main()
