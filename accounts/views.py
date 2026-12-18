from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render

from .activation_forms import LicenseActivationForm
from .forms import LoginForm, ProfileForm
from .licensing import (
    LicenseExpiredError,
    LicenseValidationError,
    has_admin_user,
    verify_license_key,
)
from .models import LicenseActivation, Role, User


def root_view(request):
    if request.user.is_authenticated:
        return redirect_dashboard(request)
    return redirect('accounts:login')


def activation_view(request):
    setup_required = not has_admin_user()
    activation = LicenseActivation.objects.filter(pk=1).first()
    if not setup_required and activation is None:
        return redirect('accounts:login')
    if not setup_required and activation is not None:
        try:
            verify_license_key(activation.license_key)
        except LicenseValidationError:
            pass
        else:
            return redirect('accounts:login')

    form = LicenseActivationForm(
        request.POST or None,
        request.FILES or None,
        setup_required=setup_required,
    )
    if request.method == 'POST' and form.is_valid():
        try:
            claims = verify_license_key(form.cleaned_data['license_key'])
        except LicenseExpiredError:
            form.add_error('license_key', 'This license has expired. Enter a renewal key.')
        except LicenseValidationError:
            form.add_error('license_key', 'The license key is invalid. Check it and try again.')
        else:
            saved = False
            try:
                with transaction.atomic():
                    if setup_required:
                        if has_admin_user():
                            form.add_error(
                                None,
                                'An administrator was created during setup. Please sign in.',
                            )
                        else:
                            User.objects.create_superuser(
                                username=form.cleaned_data['admin_email'],
                                email=form.cleaned_data['admin_email'],
                                password=form.cleaned_data['admin_password'],
                                role=Role.ADMIN,
                            )
                    if not form.errors:
                        activation_defaults = {
                            'license_key': form.cleaned_data['license_key'],
                        }
                        if setup_required:
                            activation_defaults['business_name'] = form.cleaned_data['business_name']
                            if form.cleaned_data.get('logo'):
                                activation_defaults['logo'] = form.cleaned_data['logo']
                        LicenseActivation.objects.update_or_create(
                            pk=1,
                            defaults=activation_defaults,
                        )
                        saved = True
            except IntegrityError:
                form.add_error(
                    None,
                    'The administrator account could not be created. Check the email and try again.',
                )

            if saved:
                messages.success(
                    request,
                    f'Activation complete for {claims.clinic_name}. Sign in to continue.',
                )
                return redirect('accounts:login')

    return render(request, 'accounts/activation.html', {
        'form': form,
        'setup_required': setup_required,
    })


class AppLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(self.request, f'Welcome back, {form.get_user().display_name}!')
        return super().form_valid(form)


@login_required
def redirect_dashboard(request):
    """Send each user to the dashboard that matches their role."""
    role = request.user.role
    if request.user.is_superuser or role == Role.ADMIN:
        return redirect('manage_panel:dashboard')
    if role == Role.DENTIST:
        return redirect('clinic:dentist_dashboard')
    if role == Role.RECEPTIONIST:
        return redirect('clinic:receptionist_dashboard')
    return redirect('clinic:patient_dashboard')


@login_required
def profile_view(request):
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('accounts:profile')
    else:
        form = ProfileForm(instance=request.user)
    return render(request, 'accounts/profile.html', {'form': form})
