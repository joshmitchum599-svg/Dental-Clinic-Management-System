from datetime import time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import LicenseActivation, Role, User
from .ical import build_appointment_calendar
from .models import Appointment, AppointmentStatus, Service
from .templatetags.clinic_extras import currency


class AppointmentCalendarTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='calendar-admin', password='test-password', role=Role.ADMIN
        )
        self.dentist = User.objects.create_user(
            username='calendar-dentist',
            first_name='Dana',
            last_name='Dentist',
            password='test-password',
            role=Role.DENTIST,
        )
        self.other_dentist = User.objects.create_user(
            username='other-dentist',
            first_name='Alex',
            last_name='Other',
            password='test-password',
            role=Role.DENTIST,
        )
        self.receptionist = User.objects.create_user(
            username='calendar-receptionist',
            password='test-password',
            role=Role.RECEPTIONIST,
        )
        self.patient = User.objects.create_user(
            username='calendar-patient',
            first_name='Pat',
            last_name='Patient',
            password='test-password',
            role=Role.PATIENT,
        )
        self.other_patient = User.objects.create_user(
            username='other-patient',
            password='test-password',
            role=Role.PATIENT,
        )
        self.service = Service.objects.create(
            name='Root canal, molar', duration_minutes=45
        )
        self.appointment = self.create_appointment()

    def create_appointment(
        self,
        *,
        days=2,
        dentist=None,
        patient=None,
        status=AppointmentStatus.CONFIRMED,
    ):
        return Appointment.objects.create(
            patient=patient or self.patient,
            dentist=dentist or self.dentist,
            service=self.service,
            date=timezone.localdate() + timedelta(days=days),
            time=time(9, 15),
            status=status,
        )

    def test_single_appointment_export_has_local_times_details_and_reminder(self):
        self.client.force_login(self.admin)
        LicenseActivation.objects.create(
            pk=1,
            license_key='test-license',
            business_name='Bright Smiles, Clinic',
        )

        with patch('accounts.middleware.verify_license_key'):
            response = self.client.get(
                reverse('clinic:appointment_calendar', args=[self.appointment.pk])
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn('text/calendar', response['Content-Type'])
        self.assertEqual(
            response['Content-Disposition'],
            f'attachment; filename="appointment-{self.appointment.pk}.ics"',
        )
        calendar = response.content.decode('utf-8').replace('\r\n ', '')
        appointment_date = self.appointment.date.strftime('%Y%m%d')
        self.assertIn(f'DTSTART;TZID=Asia/Kolkata:{appointment_date}T091500', calendar)
        self.assertIn(f'DTEND;TZID=Asia/Kolkata:{appointment_date}T100000', calendar)
        self.assertIn('SUMMARY:Root canal\\, molar - Pat Patient', calendar)
        self.assertIn('Patient: Pat Patient', calendar)
        self.assertIn('Dentist: Dr. Dana Dentist', calendar)
        self.assertIn('Clinic: Bright Smiles\\, Clinic', calendar)
        self.assertIn('LOCATION:Bright Smiles\\, Clinic', calendar)
        self.assertIn('TRIGGER:-PT30M', calendar)
        self.assertIn('BEGIN:VTIMEZONE', calendar)
        self.assertTrue(calendar.endswith('END:VCALENDAR\r\n'))
        self.assertTrue(
            all(len(line) <= 75 for line in response.content.split(b'\r\n'))
        )

    def test_patient_can_export_only_their_own_appointment(self):
        self.client.force_login(self.other_patient)
        response = self.client.get(
            reverse('clinic:appointment_calendar', args=[self.appointment.pk])
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.patient)
        response = self.client.get(
            reverse('clinic:appointment_calendar', args=[self.appointment.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_appointment_pages_and_staff_dashboards_link_to_calendar_exports(self):
        self.client.force_login(self.admin)
        for url in (
            reverse('clinic:appointment_list'),
            reverse('clinic:appointment_detail', args=[self.appointment.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(
                    response,
                    reverse('clinic:appointment_calendar', args=[self.appointment.pk]),
                )

        for user, url in (
            (self.admin, reverse('manage_panel:dashboard')),
            (self.dentist, reverse('clinic:dentist_dashboard')),
            (self.receptionist, reverse('clinic:receptionist_dashboard')),
        ):
            self.client.force_login(user)
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(
                    response, reverse('clinic:appointment_schedule_calendar')
                )

    def test_schedule_export_is_upcoming_and_dentist_scoped(self):
        other_dentist_appointment = self.create_appointment(
            days=3, dentist=self.other_dentist
        )
        cancelled_appointment = self.create_appointment(
            days=4, status=AppointmentStatus.CANCELLED
        )
        past_appointment = self.create_appointment(
            days=-1, status=AppointmentStatus.CONFIRMED
        )
        self.client.force_login(self.dentist)

        response = self.client.get(reverse('clinic:appointment_schedule_calendar'))
        dentist_calendar = response.content.decode('utf-8')
        self.assertEqual(response.status_code, 200)
        self.assertIn(f'UID:appointment-{self.appointment.pk}@dentacare.local', dentist_calendar)
        self.assertNotIn(
            f'UID:appointment-{other_dentist_appointment.pk}@dentacare.local',
            dentist_calendar,
        )
        self.assertNotIn(
            f'UID:appointment-{cancelled_appointment.pk}@dentacare.local',
            dentist_calendar,
        )
        self.assertNotIn(
            f'UID:appointment-{past_appointment.pk}@dentacare.local',
            dentist_calendar,
        )

        self.client.force_login(self.receptionist)
        response = self.client.get(reverse('clinic:appointment_schedule_calendar'))
        clinic_calendar = response.content.decode('utf-8')
        self.assertIn(
            f'UID:appointment-{self.appointment.pk}@dentacare.local', clinic_calendar
        )
        self.assertIn(
            f'UID:appointment-{other_dentist_appointment.pk}@dentacare.local',
            clinic_calendar,
        )
        self.assertNotIn(
            f'UID:appointment-{cancelled_appointment.pk}@dentacare.local',
            clinic_calendar,
        )

        self.client.force_login(self.admin)
        response = self.client.get(reverse('clinic:appointment_schedule_calendar'))
        self.assertIn(
            f'UID:appointment-{other_dentist_appointment.pk}@dentacare.local',
            response.content.decode('utf-8'),
        )

        self.client.force_login(self.patient)
        response = self.client.get(reverse('clinic:appointment_schedule_calendar'))
        self.assertEqual(response.status_code, 403)


class CurrencyFormattingTests(TestCase):
    @override_settings(CLINIC_CURRENCY='KES')
    def test_currency_filter_formats_amount_with_default_currency(self):
        self.assertEqual(currency(1234.5), 'KES 1,234')
        self.assertEqual(currency(None), 'KES None')

    @override_settings(CLINIC_CURRENCY='USD')
    def test_currency_filter_uses_configured_currency(self):
        self.assertEqual(currency(75), 'USD 75')
