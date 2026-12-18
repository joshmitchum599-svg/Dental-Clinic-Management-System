from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q

from .forms import BootstrapMixin

User = get_user_model()


class LicenseActivationForm(BootstrapMixin, forms.Form):
    license_key = forms.CharField(
        label='License Key',
        max_length=4096,
        widget=forms.Textarea(attrs={'rows': 4, 'spellcheck': 'false'}),
    )
    business_name = forms.CharField(label='Business Name', max_length=150, required=False)
    logo = forms.ImageField(label='Business Logo', required=False)
    admin_email = forms.EmailField(label='Admin Email', max_length=150, required=False)
    admin_password = forms.CharField(
        label='Admin Password',
        min_length=6,
        required=False,
        widget=forms.PasswordInput(),
    )
    admin_password_confirm = forms.CharField(
        label='Confirm Admin Password',
        required=False,
        widget=forms.PasswordInput(),
    )

    def __init__(self, *args, setup_required=True, **kwargs):
        self.setup_required = setup_required
        super().__init__(*args, **kwargs)
        if setup_required:
            for name in (
                'business_name',
                'admin_email',
                'admin_password',
                'admin_password_confirm',
            ):
                self.fields[name].required = True
        else:
            for name in (
                'business_name',
                'logo',
                'admin_email',
                'admin_password',
                'admin_password_confirm',
            ):
                self.fields.pop(name)
        self._style()

    def clean(self):
        cleaned_data = super().clean()
        if not self.setup_required:
            return cleaned_data

        business_name = cleaned_data.get('business_name')
        if business_name:
            cleaned_data['business_name'] = business_name.strip()
            if not cleaned_data['business_name']:
                self.add_error('business_name', 'Enter your business name.')

        email = cleaned_data.get('admin_email')
        password = cleaned_data.get('admin_password')
        password_confirm = cleaned_data.get('admin_password_confirm')
        if email:
            email = email.strip().lower()
            cleaned_data['admin_email'] = email
            if User.objects.filter(
                Q(username__iexact=email) | Q(email__iexact=email)
            ).exists():
                self.add_error('admin_email', 'An account already uses this email.')
        if password and password_confirm and password != password_confirm:
            self.add_error('admin_password_confirm', 'The passwords do not match.')
        if email and password:
            candidate = User(username=email, email=email)
            try:
                validate_password(password, user=candidate)
            except DjangoValidationError as exc:
                self.add_error('admin_password', exc)
        return cleaned_data
