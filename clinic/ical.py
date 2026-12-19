from datetime import datetime, timedelta, timezone as datetime_timezone
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


def _escape_text(value):
    return (
        str(value)
        .replace('\\', '\\\\')
        .replace('\r\n', '\n')
        .replace('\r', '\n')
        .replace('\n', '\\n')
        .replace(',', '\\,')
        .replace(';', '\\;')
    )


def _fold_line(line):
    folded = []
    current = ''
    current_bytes = 0
    for character in line:
        character_bytes = len(character.encode('utf-8'))
        limit = 75 if not folded else 74
        if current_bytes + character_bytes > limit:
            folded.append(current)
            current = f' {character}'
            current_bytes = 1 + character_bytes
        else:
            current += character
            current_bytes += character_bytes
    folded.append(current)
    return folded


def _utc_offset(value):
    offset_minutes = int(value.utcoffset().total_seconds() // 60)
    sign = '+' if offset_minutes >= 0 else '-'
    hours, minutes = divmod(abs(offset_minutes), 60)
    return f'{sign}{hours:02d}{minutes:02d}'


def _timezone_component(local_start):
    timezone_name = settings.TIME_ZONE
    offset = _utc_offset(local_start)
    display_name = _escape_text(local_start.tzname() or timezone_name)
    return [
        'BEGIN:VTIMEZONE',
        f'TZID:{timezone_name}',
        f'X-LIC-LOCATION:{timezone_name}',
        'BEGIN:STANDARD',
        'DTSTART:19700101T000000',
        f'TZOFFSETFROM:{offset}',
        f'TZOFFSETTO:{offset}',
        f'TZNAME:{display_name}',
        'END:STANDARD',
        'END:VTIMEZONE',
    ]


def _appointment_lines(appointment, clinic_name, local_timezone, stamp):
    start = datetime.combine(appointment.date, appointment.time, tzinfo=local_timezone)
    duration = appointment.service.duration_minutes if appointment.service else 30
    end = start + timedelta(minutes=max(duration, 1))
    service_name = (
        appointment.service.name if appointment.service
        else appointment.reason.strip() or 'Dental appointment'
    )
    dentist_name = (
        f'Dr. {appointment.dentist.display_name}'
        if appointment.dentist else 'Unassigned'
    )
    description = (
        f'Patient: {appointment.patient.display_name}\n'
        f'Treatment/Service: {service_name}\n'
        f'Dentist: {dentist_name}\n'
        f'Clinic: {clinic_name}'
    )

    return [
        'BEGIN:VEVENT',
        f'UID:appointment-{appointment.pk}@dentacare.local',
        f'DTSTAMP:{stamp}',
        f'DTSTART;TZID={settings.TIME_ZONE}:{start:%Y%m%dT%H%M%S}',
        f'DTEND;TZID={settings.TIME_ZONE}:{end:%Y%m%dT%H%M%S}',
        f'SUMMARY:{_escape_text(f"{service_name} - {appointment.patient.display_name}")}',
        f'LOCATION:{_escape_text(clinic_name)}',
        f'DESCRIPTION:{_escape_text(description)}',
        'BEGIN:VALARM',
        'TRIGGER:-PT30M',
        'ACTION:DISPLAY',
        f'DESCRIPTION:{_escape_text(f"Appointment reminder: {service_name}")}',
        'END:VALARM',
        'END:VEVENT',
    ]


def build_appointment_calendar(appointments, clinic_name):
    local_timezone = ZoneInfo(settings.TIME_ZONE)
    appointments = list(appointments)
    if appointments:
        first_start = datetime.combine(
            appointments[0].date, appointments[0].time, tzinfo=local_timezone
        )
    else:
        first_start = timezone.localtime(timezone.now(), local_timezone)

    stamp = timezone.now().astimezone(datetime_timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines = [
        'BEGIN:VCALENDAR',
        'PRODID:-//DentaCare//Appointment Calendar//EN',
        'VERSION:2.0',
        'CALSCALE:GREGORIAN',
        'METHOD:PUBLISH',
        *_timezone_component(first_start),
    ]
    for appointment in appointments:
        lines.extend(
            _appointment_lines(appointment, clinic_name, local_timezone, stamp)
        )
    lines.append('END:VCALENDAR')
    return '\r\n'.join(
        folded_line
        for line in lines
        for folded_line in _fold_line(line)
    ) + '\r\n'
