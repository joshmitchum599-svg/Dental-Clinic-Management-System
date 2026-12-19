import base64
import io
import json
import os
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

import desktop_launcher
from .models import LicenseActivation, Role, User


def make_license(private_key, clinic_name='Test Clinic', expires_at=None):
    payload = {'clinicName': clinic_name}
    if expires_at is not None:
        payload['expiresAt'] = expires_at.isoformat()
    payload_bytes = json.dumps(
        payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False
    ).encode('utf-8')
    signature = private_key.sign(payload_bytes)

    def encode(part):
        return base64.urlsafe_b64encode(part).rstrip(b'=').decode('ascii')

    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return f'{encode(payload_bytes)}.{encode(signature)}', encode(public_key)


class InternalPortalTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='existing-admin',
            password='test-password',
            role=Role.ADMIN,
        )

    def test_root_sends_anonymous_users_to_staff_login(self):
        response = self.client.get(reverse('root'))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('accounts:login'))

    def test_root_sends_authenticated_staff_to_their_dashboard(self):
        user = User.objects.create_user(
            username='staff-admin',
            password='test-password',
            role=Role.ADMIN,
        )
        self.client.force_login(user)

        response = self.client.get(reverse('root'))

        self.assertRedirects(response, reverse('manage_panel:dashboard'))

    def test_public_pages_and_signup_are_unavailable(self):
        for path in (
            '/about/',
            '/services/',
            '/contact/',
            '/accounts/signup/',
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_removed_ai_assistant_pages_are_unavailable(self):
        for path in (
            '/ai/',
            '/ai/symptom-checker/',
            '/ai/cost-estimator/',
            '/ai/chatbot/',
            '/ai/chatbot/api/',
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_login_page_has_no_self_signup_link(self):
        response = self.client.get(reverse('accounts:login'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Sign up')


class DesktopLauncherPathTests(TestCase):
    def test_apply_migrations_redirects_missing_standard_streams(self):
        with TemporaryDirectory() as data_directory:
            with patch.object(desktop_launcher, '_stdio_log_file', None), \
                    patch.dict(os.environ, {'DENTACARE_DATA_DIR': data_directory}), \
                    patch('desktop_launcher.sys.stdout', None), \
                    patch('desktop_launcher.sys.stderr', None):
                desktop_launcher.apply_migrations()

                self.assertIsNotNone(desktop_launcher.sys.stdout)
                self.assertIs(desktop_launcher.sys.stdout, desktop_launcher.sys.stderr)
                self.addCleanup(desktop_launcher.sys.stdout.close)

            self.assertTrue((Path(data_directory) / 'dentacare.log').is_file())

    def test_missing_standard_streams_fall_back_to_string_io(self):
        with patch.object(desktop_launcher, '_stdio_log_file', None), \
                patch('desktop_launcher.Path.open', side_effect=OSError('unavailable')), \
                patch('desktop_launcher.sys.stdout', None), \
                patch('desktop_launcher.sys.stderr', None):
            desktop_launcher._redirect_missing_stdio()

            self.assertIsInstance(desktop_launcher.sys.stdout, io.StringIO)
            self.assertIs(desktop_launcher.sys.stdout, desktop_launcher.sys.stderr)
            self.addCleanup(desktop_launcher.sys.stdout.close)

    def test_native_window_enables_downloads_and_uses_expected_size(self):
        webview = SimpleNamespace(
            settings={},
            create_window=Mock(),
            start=Mock(),
        )
        url = 'http://127.0.0.1:12345/'

        with patch.dict('sys.modules', {'webview': webview}), \
                patch('desktop_launcher.webbrowser.open') as open_browser:
            self.assertTrue(desktop_launcher.open_native_window(url))

        self.assertTrue(webview.settings['ALLOW_DOWNLOADS'])
        webview.create_window.assert_called_once_with(
            'DentaCare',
            url,
            width=1280,
            height=800,
            min_size=(1024, 700),
            resizable=True,
        )
        webview.start.assert_called_once_with()
        open_browser.assert_not_called()

    def test_native_window_failure_falls_back_to_system_browser(self):
        webview = SimpleNamespace(
            settings={},
            create_window=Mock(side_effect=RuntimeError('native UI unavailable')),
            start=Mock(),
        )
        url = 'http://127.0.0.1:12345/'

        with patch.dict('sys.modules', {'webview': webview}), \
                patch('desktop_launcher.logging.exception'), \
                patch('desktop_launcher.webbrowser.open') as open_browser:
            self.assertFalse(desktop_launcher.open_native_window(url))

        open_browser.assert_called_once_with(url)
        webview.start.assert_not_called()

    def test_windows_uses_local_app_data(self):
        with patch.dict(
            os.environ,
            {'LOCALAPPDATA': r'C:\Users\Clinic\AppData\Local'},
            clear=True,
        ), patch('desktop_launcher.sys.platform', 'win32'):
            self.assertEqual(
                desktop_launcher.get_data_directory(),
                Path(r'C:\Users\Clinic\AppData\Local') / 'DentaCare',
            )

    def test_macos_uses_application_support(self):
        with patch.dict(os.environ, {}, clear=True), patch(
            'desktop_launcher.sys.platform', 'darwin'
        ), patch('desktop_launcher.Path.home', return_value=Path('/Users/clinic')):
            self.assertEqual(
                desktop_launcher.get_data_directory(),
                Path('/Users/clinic/Library/Application Support/DentaCare'),
            )


class FirstRunActivationTests(TestCase):
    def test_first_run_requires_activation_before_sign_in(self):
        self.assertRedirects(
            self.client.get(reverse('root')),
            reverse('activation'),
        )
        self.assertRedirects(
            self.client.get(reverse('accounts:login')),
            reverse('activation'),
        )
        self.assertContains(self.client.get(reverse('activation')), 'Activate Software')

    def test_invalid_key_does_not_create_an_admin(self):
        response = self.client.post(reverse('activation'), {
            'license_key': 'not-a-valid-license',
            'business_name': 'Example Dental Clinic',
            'admin_email': 'owner@clinic.example',
            'admin_password': 'Sapphire!672_Harbor',
            'admin_password_confirm': 'Sapphire!672_Harbor',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The license key is invalid.')
        self.assertFalse(User.objects.filter(role=Role.ADMIN).exists())
        self.assertFalse(LicenseActivation.objects.exists())

    def test_valid_key_creates_admin_and_persists_activation(self):
        private_key = Ed25519PrivateKey.generate()
        license_key, public_key = make_license(private_key)
        password = 'Sapphire!672_Harbor'
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1), color='blue').save(image_buffer, format='PNG')

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root), patch(
            'accounts.licensing.PUBLIC_KEY_B64', public_key
        ):
            response = self.client.post(reverse('activation'), {
                'license_key': license_key,
                'business_name': '  Example Dental Clinic  ',
                'logo': SimpleUploadedFile(
                    'clinic-logo.png',
                    image_buffer.getvalue(),
                    content_type='image/png',
                ),
                'admin_email': 'owner@clinic.example',
                'admin_password': password,
                'admin_password_confirm': password,
            })
            activation = LicenseActivation.objects.get(pk=1)
            self.assertTrue(activation.logo.storage.exists(activation.logo.name))
            login_response = self.client.get(reverse('accounts:login'))
            self.assertContains(login_response, 'Example Dental Clinic')
            self.assertContains(login_response, activation.logo.url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('accounts:login'))
        admin = User.objects.get(username='owner@clinic.example')
        self.assertEqual(admin.email, 'owner@clinic.example')
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password(password))
        self.assertEqual(activation.license_key, license_key)
        self.assertEqual(activation.business_name, 'Example Dental Clinic')

    def test_expired_key_gates_sign_in_until_renewed(self):
        admin = User.objects.create_user(
            username='renewal-admin',
            password='test-password',
            role=Role.ADMIN,
        )
        private_key = Ed25519PrivateKey.generate()
        today = datetime.now(timezone.utc).date()
        expired_key, public_key = make_license(
            private_key, expires_at=today - timedelta(days=1)
        )
        renewed_key, _ = make_license(
            private_key, expires_at=today + timedelta(days=30)
        )
        LicenseActivation.objects.create(pk=1, license_key=expired_key)

        with patch('accounts.licensing.PUBLIC_KEY_B64', public_key):
            response = self.client.get(reverse('accounts:login'))
            self.assertRedirects(response, reverse('activation'))

            response = self.client.get(reverse('activation'))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, 'Admin Email')

            response = self.client.post(reverse('activation'), {
                'license_key': renewed_key,
            })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('accounts:login'))
        self.assertEqual(LicenseActivation.objects.get(pk=1).license_key, renewed_key)
        self.assertTrue(User.objects.filter(pk=admin.pk).exists())
