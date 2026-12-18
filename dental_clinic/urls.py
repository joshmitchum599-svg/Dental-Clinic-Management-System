import re

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path, re_path
from django.views.static import serve

from accounts import views as account_views

urlpatterns = [
    path('', account_views.root_view, name='root'),
    path('activate/', account_views.activation_view, name='activation'),
    path('accounts/', include('accounts.urls')),
    path('app/', include('clinic.urls')),
    path('manage/', include('manage_panel.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
elif settings.DESKTOP_MODE:
    urlpatterns += [
        re_path(
            r'^%s(?P<path>.*)$' % re.escape(settings.MEDIA_URL.lstrip('/')),
            serve,
            {'document_root': settings.MEDIA_ROOT},
        ),
        re_path(
            r'^%s(?P<path>.*)$' % re.escape(settings.STATIC_URL.lstrip('/')),
            serve,
            {'document_root': settings.STATICFILES_DIRS[0]},
        ),
    ]
