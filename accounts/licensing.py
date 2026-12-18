import base64
import binascii
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.contrib.auth import get_user_model
from django.db.models import Q

from .models import Role

PUBLIC_KEY_B64 = "o787FkTeNYJtWluh8jnKlLDqnPrS2n6HVYWKKBW0u8k"
_B64URL_RE = re.compile(r'^[A-Za-z0-9_-]+$')
_ISO_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class LicenseValidationError(ValueError):
    pass


class LicenseExpiredError(LicenseValidationError):
    pass


@dataclass(frozen=True)
class LicenseClaims:
    clinic_name: str
    expires_at: date | None


def _decode_part(value):
    if not _B64URL_RE.fullmatch(value):
        raise LicenseValidationError('Malformed license key.')
    try:
        return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
    except (binascii.Error, ValueError) as exc:
        raise LicenseValidationError('Malformed license key.') from exc


def verify_license_key(license_key):
    if not isinstance(license_key, str) or len(license_key) > 4096:
        raise LicenseValidationError('Malformed license key.')

    parts = license_key.split('.')
    if len(parts) != 2:
        raise LicenseValidationError('Malformed license key.')
    payload_bytes, signature = (_decode_part(part) for part in parts)
    if len(signature) != 64:
        raise LicenseValidationError('Malformed license signature.')

    try:
        claims = json.loads(payload_bytes.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LicenseValidationError('Malformed license payload.') from exc
    if not isinstance(claims, dict):
        raise LicenseValidationError('Malformed license payload.')

    canonical_payload = json.dumps(
        claims, sort_keys=True, separators=(',', ':'), ensure_ascii=False
    ).encode('utf-8')
    if canonical_payload != payload_bytes:
        raise LicenseValidationError('Malformed license payload.')

    public_key_bytes = _decode_part(PUBLIC_KEY_B64)
    try:
        Ed25519PublicKey.from_public_bytes(public_key_bytes).verify(
            signature, canonical_payload
        )
    except InvalidSignature as exc:
        raise LicenseValidationError('Invalid license signature.') from exc

    expected_fields = {'clinicName'}
    if 'expiresAt' in claims:
        expected_fields.add('expiresAt')
    if set(claims) != expected_fields:
        raise LicenseValidationError('Unsupported license payload.')

    clinic_name = claims.get('clinicName')
    if (
        not isinstance(clinic_name, str)
        or not clinic_name
        or clinic_name != clinic_name.strip()
        or len(clinic_name) > 150
    ):
        raise LicenseValidationError('Invalid clinic name in license.')

    expires_at = None
    if 'expiresAt' in claims:
        raw_expiry = claims['expiresAt']
        if not isinstance(raw_expiry, str) or not _ISO_DATE_RE.fullmatch(raw_expiry):
            raise LicenseValidationError('Invalid license expiry date.')
        try:
            expires_at = date.fromisoformat(raw_expiry)
        except ValueError as exc:
            raise LicenseValidationError('Invalid license expiry date.') from exc
        if expires_at < datetime.now(timezone.utc).date():
            raise LicenseExpiredError('License has expired.')

    return LicenseClaims(clinic_name=clinic_name, expires_at=expires_at)


def has_admin_user():
    User = get_user_model()
    return User.objects.filter(
        Q(role=Role.ADMIN) | Q(is_superuser=True)
    ).exists()
