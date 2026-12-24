"""Manual, consent-based updater for the standalone Windows distribution."""
from dataclasses import dataclass
from pathlib import Path
import ctypes
import hashlib
import hmac
import json
import os
import re
import shutil
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

REPO = 'OmerSulymany/PDFEditorHE'
RELEASES_URL = f'https://github.com/{REPO}/releases'
LATEST_API = f'https://api.github.com/repos/{REPO}/releases/latest'
STORE_URL = 'ms-windows-store://pdp/?productid=9MVS8ZDFP4BN'
_MAX_JSON = 2 * 1024 * 1024
_MAX_INSTALLER = 600 * 1024 * 1024
_TIMEOUT = 20
_ALLOWED_DOWNLOAD_HOSTS = frozenset(('github.com', 'release-assets.githubusercontent.com',
                                    'objects.githubusercontent.com', 'github-releases.githubusercontent.com'))


class UpdateError(Exception):
    pass


class UpdateCancelled(UpdateError):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    filename: str
    url: str
    sha256: str
    size: int


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r'v?(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})(?:\.0)?', value, re.ASCII):
        raise UpdateError('Invalid stable release version')
    return tuple(int(x) for x in value.lstrip('v').split('.')[:3])


def is_packaged():
    """Never use the standalone installer from inside an MSIX/Store package."""
    if (Path(__file__).resolve().parent / 'AppxManifest.xml').is_file():
        return True
    if sys.platform != 'win32':
        return False
    try:
        func = ctypes.windll.kernel32.GetCurrentPackageFullName
        func.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p]
        func.restype = ctypes.c_long
        length = ctypes.c_uint32(0)
        # APPMODEL_ERROR_NO_PACKAGE (15700) is the only non-packaged result.
        # Unknown failures are conservative: do not offer external installation.
        return func(ctypes.byref(length), None) != 15700
    except (AttributeError, OSError):
        return True


def _valid_https(url, hosts):
    try:
        p = urlsplit(url)
        return (p.scheme == 'https' and p.hostname in hosts and not p.username
                and not p.password and p.port in (None, 443) and not p.fragment)
    except (TypeError, ValueError):
        return False


class _RedirectPolicy(HTTPRedirectHandler):
    def __init__(self, hosts):
        super().__init__()
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _valid_https(newurl, self.hosts):
            raise UpdateError('Untrusted update redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, hosts, accept):
    if not _valid_https(url, hosts):
        raise UpdateError('Untrusted update URL')
    request = Request(url, headers={'User-Agent': 'PDFEditorHE-Updater', 'Accept': accept,
                                    'Accept-Encoding': 'identity'})
    return build_opener(_RedirectPolicy(hosts)).open(request, timeout=_TIMEOUT)


def _cancel(cancelled):
    if cancelled():
        raise UpdateCancelled('Cancelled')


def parse_release(data, current):
    if not isinstance(data, dict) or data.get('draft') is not False or data.get('prerelease') is not False:
        raise UpdateError('Not a published stable release')
    tag = data.get('tag_name')
    version = version_tuple(tag)
    if version <= version_tuple(current):
        return None
    version_text = '.'.join(map(str, version))
    filename = f'PDFEditorHE_{version_text}.0_x64_Setup.exe'
    if not isinstance(data.get('assets'), list):
        raise UpdateError('No release assets')
    assets = [a for a in data['assets'] if isinstance(a, dict) and a.get('name') == filename]
    if len(assets) != 1:
        raise UpdateError('No matching Windows x64 installer')
    a = assets[0]
    # Only this exact repository, tag and expected setup filename are trusted.
    url = f'{RELEASES_URL}/download/{tag}/{filename}'
    if a.get('browser_download_url') != url or a.get('state') != 'uploaded':
        raise UpdateError('Unexpected installer URL or upload state')
    digest, size = a.get('digest'), a.get('size')
    if not isinstance(digest, str) or not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest):
        raise UpdateError('No verified SHA-256 digest from GitHub')
    if type(size) is not int or not (0 < size <= _MAX_INSTALLER):
        raise UpdateError('Invalid installer size')
    return Release(version_text, filename, url, digest[7:].lower(), size)


def check_for_update(current, cancelled=lambda: False):
    _cancel(cancelled)
    with _open(LATEST_API, {'api.github.com'}, 'application/vnd.github+json') as response:
        raw = response.read(_MAX_JSON + 1)
    _cancel(cancelled)
    if len(raw) > _MAX_JSON:
        raise UpdateError('Release metadata is too large')
    return parse_release(json.loads(raw), current)


def _mark_download(path, source_url):
    # Preserve Windows' downloaded-from-the-internet marking so normal Windows
    # protections (including SmartScreen) apply when the user opens the EXE.
    if sys.platform == 'win32':
        with open(str(path) + ':Zone.Identifier', 'w', encoding='ascii', newline='\r\n') as stream:
            stream.write('[ZoneTransfer]\nZoneId=3\nHostUrl=' + source_url + '\n')


def download_installer(release, cancelled=lambda: False, progress=lambda _: None):
    _cancel(cancelled)
    folder = Path(tempfile.mkdtemp(prefix='PDFEditorHE-update-'))
    partial = folder / (release.filename + '.part')
    output = folder / release.filename
    digest, count, last_progress = hashlib.sha256(), 0, 0.0
    try:
        with _open(release.url, _ALLOWED_DOWNLOAD_HOSTS, 'application/octet-stream') as response, partial.open('xb') as out:
            while True:
                _cancel(cancelled)
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                count += len(chunk)
                if count > release.size:
                    raise UpdateError('Unexpected download size')
                digest.update(chunk)
                out.write(chunk)
                now = time.monotonic()
                if now - last_progress >= 0.12:
                    progress(min(99, count * 100 // release.size))
                    last_progress = now
        _cancel(cancelled)
        if count != release.size or not hmac.compare_digest(digest.hexdigest(), release.sha256):
            raise UpdateError('Installer integrity check failed')
        with partial.open('rb') as f:
            if f.read(2) != b'MZ':
                raise UpdateError('Not a Windows executable')
        partial.replace(output)
        _mark_download(output, release.url)
        progress(100)
        return output
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def open_installer(release, path):
    """Run a verified standalone update only after the editor's event loop exits."""
    path = Path(path)
    if (sys.platform != "win32" or is_packaged() or path.name != release.filename
            or path.is_symlink() or path.parent.is_symlink()
            or path.parent.parent.resolve() != Path(tempfile.gettempdir()).resolve()
            or not path.parent.name.startswith("PDFEditorHE-update-")):
        raise UpdateError("Unexpected update path")
    # Save and security prompts can leave the file on disk for a long time.
    # Recheck it immediately before asking the Windows shell to open it.
    with path.open("rb") as stream:
        if (os.fstat(stream.fileno()).st_size != release.size
                or not hmac.compare_digest(hashlib.file_digest(stream, "sha256").hexdigest(), release.sha256)):
            raise UpdateError("Installer changed before launch")
    os.startfile(str(path), "open", arguments=f"/WAITPID={os.getpid()}", cwd=str(path.parent))


def discard_download(path):
    # Only clean directories created by our updater, never arbitrary paths.
    path = Path(path)
    if path.parent.parent == Path(tempfile.gettempdir()) and path.parent.name.startswith('PDFEditorHE-update-'):
        shutil.rmtree(path.parent, ignore_errors=True)
