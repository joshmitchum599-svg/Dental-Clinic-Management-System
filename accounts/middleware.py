from urllib.parse import urlparse

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

from .licensing import LicenseValidationError, has_admin_user, verify_license_key
from .models import LicenseActivation


class LicenseActivationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        static_path = urlparse(settings.STATIC_URL).path
        self.static_prefix = static_path if static_path.startswith('/') else f'/{static_path}'
        if not self.static_prefix.endswith('/'):
            self.static_prefix += '/'
        self.activation_path = reverse('activation')

    def __call__(self, request):
        if request.path_info.startswith(self.static_prefix):
            return self.get_response(request)
        if request.path_info == self.activation_path:
            return self.get_response(request)

        if not has_admin_user():
            return redirect('activation')

        activation = LicenseActivation.objects.filter(pk=1).first()
        if activation is not None:
            try:
                verify_license_key(activation.license_key)
            except LicenseValidationError:
                return redirect('activation')

        return self.get_response(request)
