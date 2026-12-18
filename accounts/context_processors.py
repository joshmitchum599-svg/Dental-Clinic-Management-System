from .models import LicenseActivation, Role


def theme_context(request):
    """Expose the active theme (based on the logged-in user's role) to templates."""
    activation = LicenseActivation.objects.filter(pk=1).first()
    brand_name = activation.business_name if activation and activation.business_name else 'DentaCare'
    brand_logo = activation.logo.url if activation and activation.logo else ''
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        theme = user.theme
    else:
        theme = {
            'name': 'theme-public',
            'label': 'DentaCare',
            'primary': '#2563eb',
            'accent': '#06b6d4',
            'gradient': 'linear-gradient(135deg, #2563eb 0%, #06b6d4 100%)',
            'icon': 'bi-hospital',
        }
    return {
        'active_theme': theme,
        'all_roles': Role,
        'brand_name': brand_name,
        'brand_logo': brand_logo,
    }
