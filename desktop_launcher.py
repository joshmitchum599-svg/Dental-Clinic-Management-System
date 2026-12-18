import os
import logging
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


HOST = '127.0.0.1'


def get_data_directory():
    configured_directory = os.environ.get('DENTACARE_DATA_DIR')
    if configured_directory:
        return Path(configured_directory).expanduser()

    if sys.platform == 'win32':
        base_directory = os.environ.get('LOCALAPPDATA')
        if base_directory:
            return Path(base_directory) / 'DentaCare'
        return Path.home() / 'AppData' / 'Local' / 'DentaCare'

    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'DentaCare'

    base_directory = os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local' / 'share'))
    return Path(base_directory) / 'DentaCare'


def prepare_runtime():
    data_directory = get_data_directory()
    media_directory = data_directory / 'media'
    media_directory.mkdir(parents=True, exist_ok=True)
    os.environ['DENTACARE_DATA_DIR'] = str(data_directory)
    os.environ['DENTACARE_MEDIA_ROOT'] = str(media_directory)
    os.environ['DENTACARE_DESKTOP'] = '1'
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dental_clinic.settings')
    return data_directory


def apply_migrations():
    import django
    from django.core.management import call_command

    django.setup()
    call_command('migrate', interactive=False)


def find_available_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
        server_socket.bind((HOST, 0))
        return server_socket.getsockname()[1]


def wait_until_ready(server_thread, server_errors, url, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server_errors:
            raise RuntimeError('The desktop web server failed to start.') from server_errors[0]
        if not server_thread.is_alive():
            raise RuntimeError('The desktop web server stopped before becoming ready.')
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except urllib.error.HTTPError:
            return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.2)
    raise TimeoutError('The desktop web server did not become ready in time.')


def main():
    data_directory = prepare_runtime()
    logging.basicConfig(
        filename=data_directory / 'desktop.log',
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s',
    )
    try:
        apply_migrations()

        from django.core.wsgi import get_wsgi_application
        from waitress import serve

        application = get_wsgi_application()
        port = find_available_port()
        url = f'http://{HOST}:{port}/'
        server_errors = []

        def run_server():
            try:
                serve(application, host=HOST, port=port, threads=8)
            except Exception as error:
                server_errors.append(error)
                logging.exception('DentaCare server failed.')

        server_thread = threading.Thread(target=run_server, name='dentacare-server', daemon=True)
        server_thread.start()
        wait_until_ready(server_thread, server_errors, url)
        webbrowser.open_new_tab(url)
        logging.info('DentaCare is running at %s', url)

        while server_thread.is_alive():
            server_thread.join(timeout=1)

        if server_errors:
            raise RuntimeError('The DentaCare server stopped unexpectedly.') from server_errors[0]
    except Exception:
        logging.exception('Desktop startup failed.')
        raise


if __name__ == '__main__':
    main()
