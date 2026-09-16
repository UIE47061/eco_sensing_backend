import unittest
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from modules.eco_sensing_app.app_auth.service import get_current_employee
from modules.travel_records.router import router as travel_records_router

EMPLOYEE_ID = UUID('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa')
VALID_PAYLOAD = {
    'origin': '台北',
    'destination': '台中',
    'transport_mode': '高鐵電子票',
    'travel_date': '2026-09-14',
}


class TravelRecordPreviewTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(travel_records_router)
        self.app = app
        self.client = TestClient(app)
        self.url = '/api/travel-records/preview'

    def _authorize(self):
        self.app.dependency_overrides[get_current_employee] = lambda: EMPLOYEE_ID
        self.addCleanup(self.app.dependency_overrides.clear)

    def test_missing_bearer_returns_401(self):
        response = self.client.post(self.url, json=VALID_PAYLOAD)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['detail'], 'Missing bearer token')

    def test_degraded_response_is_200_not_error(self):
        self._authorize()
        response = self.client.post(self.url, json=VALID_PAYLOAD)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['degraded'])
        self.assertIsNone(body['distance_km'])
        self.assertIsNone(body['co2e_kg'])
        self.assertIsNone(body['factor_id'])

    def test_missing_required_fields_returns_422(self):
        self._authorize()
        response = self.client.post(self.url, json={'origin': '台北'})
        self.assertEqual(response.status_code, 422)


if __name__ == '__main__':
    unittest.main()
