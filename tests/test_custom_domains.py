import unittest
from unittest.mock import patch, MagicMock
from app import app
from models import User

class CustomDomainTestCase(unittest.TestCase):
    def setUp(self):
        self.app = app
        self.client = self.app.test_client()
        self.app.config["TESTING"] = True
        self.app.config["WTF_CSRF_ENABLED"] = False
        
        # Mock active user: premium user
        self.premium_user = User({
            "id": 1,
            "name": "Premium User",
            "email": "premium@example.com",
            "password_hash": "hash",
            "role": "premium",
            "premium_until": "2030-01-01T00:00:00+00:00"
        })

    @patch("flask_login.utils._get_user")
    @patch("app.get_domains_for_user")
    def test_list_domains(self, mock_get_domains, mock_get_user):
        mock_get_user.return_value = self.premium_user
        mock_get_domains.return_value = [
            {"id": 1, "domain": "go.mybrand.com", "verify_token": "token123", "is_verified": True}
        ]
        
        response = self.client.get("/api/domains")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn("domains", data)
        self.assertEqual(len(data["domains"]), 1)
        self.assertEqual(data["domains"][0]["domain"], "go.mybrand.com")

    @patch("flask_login.utils._get_user")
    @patch("app.add_custom_domain")
    def test_create_domain(self, mock_add_domain, mock_get_user):
        mock_get_user.return_value = self.premium_user
        mock_add_domain.return_value = {
            "id": 1,
            "domain": "go.mybrand.com",
            "verify_token": "token123",
            "is_verified": False
        }
        
        response = self.client.post("/api/domains", json={"domain": "go.mybrand.com"})
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertEqual(data["message"], "Domain berhasil ditambahkan.")
        self.assertEqual(data["domain"]["domain"], "go.mybrand.com")
        self.assertEqual(data["dns_instructions"]["value"], "sniplink-verify=token123")

    @patch("flask_login.utils._get_user")
    @patch("app.verify_custom_domain")
    def test_verify_domain_bypass(self, mock_verify, mock_get_user):
        mock_get_user.return_value = self.premium_user
        mock_verify.return_value = (True, "Domain berhasil diverifikasi!")
        
        # Enable app.debug for bypass to be true
        self.app.debug = True
        response = self.client.post("/api/domains/1/verify", json={"bypass": True})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["message"], "Domain berhasil diverifikasi!")
        mock_verify.assert_called_once_with(1, 1, bypass=True)

    @patch("flask_login.utils._get_user")
    @patch("app.delete_custom_domain")
    def test_remove_domain(self, mock_delete, mock_get_user):
        mock_get_user.return_value = self.premium_user
        mock_delete.return_value = True
        
        response = self.client.delete("/api/domains/1")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["message"], "Domain berhasil dihapus.")
        mock_delete.assert_called_once_with(1, 1)

    @patch("flask_login.utils._get_user")
    @patch("models.get_domains_for_user")
    @patch("app.create_url")
    def test_shorten_url_with_custom_domain(self, mock_create_url, mock_get_domains, mock_get_user):
        mock_get_user.return_value = self.premium_user
        mock_get_domains.return_value = [
            {"id": 1, "domain": "go.mybrand.com", "verify_token": "token123", "is_verified": True}
        ]
        
        response = self.client.post("/api/shorten", json={
            "url": "https://google.com",
            "custom_domain": "go.mybrand.com"
        })
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertIn("go.mybrand.com", data["short_url"])
        
    @patch("app.get_domain_by_host")
    @patch("app.get_url_by_code")
    @patch("app.register_click")
    def test_redirect_with_custom_domain(self, mock_register_click, mock_get_url, mock_get_domain_by_host):
        mock_get_domain_by_host.return_value = {
            "id": 1, "domain": "go.mybrand.com", "verify_token": "token123", "is_verified": True
        }
        mock_get_url.return_value = {
            "id": 1, "original_url": "https://google.com", "short_code": "xyz"
        }
        
        response = self.client.get("/xyz", headers={"Host": "go.mybrand.com"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "https://google.com")
        mock_get_url.assert_called_once_with("xyz", domain="go.mybrand.com")


if __name__ == "__main__":
    unittest.main()
