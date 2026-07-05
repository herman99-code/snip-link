import unittest

from app import app


class ShortenApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_api_requires_login(self):
        response = self.client.post(
            "/api/shorten",
            json={"url": "https://example.com"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.get_json())


if __name__ == "__main__":
    unittest.main()
