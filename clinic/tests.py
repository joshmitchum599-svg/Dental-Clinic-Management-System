from django.test import TestCase
from django.test import override_settings

from .templatetags.clinic_extras import currency


class CurrencyFormattingTests(TestCase):
    @override_settings(CLINIC_CURRENCY='KES')
    def test_currency_filter_formats_amount_with_default_currency(self):
        self.assertEqual(currency(1234.5), 'KES 1,234')
        self.assertEqual(currency(None), 'KES None')

    @override_settings(CLINIC_CURRENCY='USD')
    def test_currency_filter_uses_configured_currency(self):
        self.assertEqual(currency(75), 'USD 75')
