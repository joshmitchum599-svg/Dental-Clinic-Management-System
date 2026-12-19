from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
datas = [
    (str(ROOT / 'templates'), 'templates'),
    (str(ROOT / 'static'), 'static'),
]
hiddenimports = ['webview']
if sys.platform == 'darwin':
    hiddenimports.append('webview.platforms.cocoa')
elif sys.platform == 'win32':
    hiddenimports.extend([
        'webview.platforms.win32',
        'webview.platforms.winforms',
        'webview.platforms.edgechromium',
        'webview.platforms.mshtml',
    ])

hiddenimports.extend([
    'dental_clinic.settings',
    'dental_clinic.urls',
    'dental_clinic.wsgi',
    'accounts.apps',
    'accounts.models',
    'accounts.context_processors',
    'accounts.forms',
    'accounts.activation_forms',
    'accounts.licensing',
    'accounts.middleware',
    'accounts.urls',
    'accounts.views',
    'clinic.apps',
    'clinic.models',
    'clinic.analytics',
    'clinic.forms',
    'clinic.no_show_risk',
    'clinic.urls',
    'clinic.views',
    'clinic.templatetags.clinic_extras',
    'clinic.management.commands.seed_demo',
    'manage_panel.apps',
    'manage_panel.models',
    'manage_panel.registry',
    'manage_panel.urls',
    'manage_panel.views',
    'django.contrib.auth.apps',
    'django.contrib.contenttypes.apps',
    'django.contrib.sessions.apps',
    'django.contrib.messages.apps',
    'django.contrib.staticfiles.apps',
    'django.contrib.humanize.apps',
    'django.contrib.auth.backends',
    'django.contrib.auth.password_validation',
    'django.contrib.sessions.backends.db',
    'django.contrib.messages.storage.session',
    'django.contrib.staticfiles.finders',
    'django.core.management.commands.migrate',
])

for package in (
    'accounts.migrations',
    'clinic.migrations',
    'django.contrib.auth.migrations',
    'django.contrib.contenttypes.migrations',
    'django.contrib.sessions.migrations',
):
    hiddenimports.extend(collect_submodules(package))


def include_bundle_data(entry):
    destination, source, _ = entry
    for path in (Path(destination), Path(source)):
        name = path.name.lower()
        if any(part.lower() == 'tools' for part in path.parts):
            return False
        if name.startswith('db.sqlite3') or name.endswith('.backup'):
            return False
        if name.startswith('.env'):
            return False
        if name.endswith(('.pem', '.key')) or ('private' in name and 'key' in name):
            return False
    return True


a = Analysis(
    [str(ROOT / 'desktop_launcher.py')],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pytest',
        'unittest',
    ],
    noarchive=False,
)
a.datas = [entry for entry in a.datas if include_bundle_data(entry)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DentaCare',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
collection = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name='DentaCare',
)

if sys.platform == 'darwin':
    app = BUNDLE(
        collection,
        name='DentaCare.app',
        icon=None,
        bundle_identifier='com.dentacare.desktop',
    )
