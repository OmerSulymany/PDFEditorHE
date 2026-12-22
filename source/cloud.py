# -*- coding: utf-8 -*-
"""
cloud.py - ייבוא/ייצוא משירותי ענן + שמירת העדפות
1. תיקיות ענן מסונכרנות במחשב (OneDrive / Google Drive / Dropbox / iCloud)
2. הורדה מקישור שיתוף (OneDrive, SharePoint, Google Drive, Dropbox, קישור ישיר)
3. OneDrive / SharePoint דרך Microsoft Graph (חשבון ארגוני - Entra ID)
"""
import os
import re
import json
import base64
import string
import urllib.parse

import requests
from i18n import T

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PDFEditorHE")
os.makedirs(APP_DIR, exist_ok=True)
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
TOKEN_CACHE = os.path.join(APP_DIR, "token_cache.bin")

DEFAULT_CONFIG = {"client_id": "", "tenant": "organizations"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PDFEditorHE/4.0"}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def get_pref(key, default=None):
    return load_config().get(key, default)


def set_pref(key, value):
    cfg = load_config()
    cfg[key] = value
    save_config(cfg)


def _safe_listdir(p):
    try:
        return os.listdir(p)
    except OSError:
        return []


def detect_cloud_folders():
    found = {}
    home = os.path.expanduser("~")

    def add(name, path):
        if path and os.path.isdir(path) and path not in found.values():
            found[name] = path

    add(T("OneDrive (אישי)"), os.environ.get("OneDriveConsumer"))
    add(T("OneDrive לעסקים"), os.environ.get("OneDriveCommercial"))
    add("OneDrive", os.environ.get("OneDrive"))
    for d in _safe_listdir(home):
        if d.startswith("OneDrive - "):
            add(d, os.path.join(home, d))
    for d in _safe_listdir(home):
        p = os.path.join(home, d)
        if os.path.isdir(p) and not d.startswith(".") and \
                any(x.endswith(" - Documents") or x.startswith("Shared Documents") for x in _safe_listdir(p)):
            add(f"SharePoint - {d}", p)
    for letter in string.ascii_uppercase:
        for sub in ("My Drive", "האחסון שלי", "Shared drives", "תיקיות אחסון שיתופיות"):
            p = os.path.join(f"{letter}:\\", sub)
            if os.path.isdir(p):
                add(f"Google Drive ({letter}:) - {sub}", p)
    add("Google Drive", os.path.join(home, "Google Drive"))
    add("Google Drive", os.path.join(home, "My Drive"))
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA")):
        if base:
            try:
                with open(os.path.join(base, "Dropbox", "info.json"), "r", encoding="utf-8") as f:
                    for k, v in json.load(f).items():
                        add(f"Dropbox ({k})", v.get("path"))
            except (OSError, ValueError, AttributeError):
                pass
    add("Dropbox", os.path.join(home, "Dropbox"))
    add("iCloud Drive", os.path.join(home, "iCloudDrive"))
    add("iCloud Drive", os.path.join(home, "iCloud Drive"))
    return found


def _direct_url_candidates(url: str):
    url = url.strip()
    u = urllib.parse.urlparse(url)
    host = u.netloc.lower()
    cands = []
    if "drive.google.com" in host or "docs.google.com" in host:
        m = re.search(r"/file/d/([\w-]+)", url) or re.search(r"[?&]id=([\w-]+)", url)
        if m:
            fid = m.group(1)
            cands.append(f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t")
            cands.append(f"https://drive.google.com/uc?export=download&id={fid}")
        return cands + [url]
    if "dropbox.com" in host:
        q = urllib.parse.parse_qs(u.query)
        q["dl"] = ["1"]
        cands.append(urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(q, doseq=True))))
        return cands + [url]
    if "sharepoint.com" in host:
        sep = "&" if u.query else "?"
        return [url + sep + "download=1", url]
    if "1drv.ms" in host or "onedrive.live.com" in host:
        enc = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii").rstrip("=")
        cands.append(f"https://api.onedrive.com/v1.0/shares/u!{enc}/root/content")
        sep = "&" if u.query else "?"
        cands.append(url + sep + "download=1")
        return cands + [url]
    return [url]


def _filename_from_response(resp, fallback=None):
    fallback = fallback or T("מסמך_מהענן.pdf")
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I)
    if m:
        return urllib.parse.unquote(m.group(1)).strip('"')
    m = re.search(r'filename="?([^";]+)"?', cd, re.I)
    if m:
        name = m.group(1)
        try:
            name = name.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        return name
    path_name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(resp.url).path))
    return path_name if path_name.lower().endswith(".pdf") else fallback


def download_from_url(url: str, timeout=60):
    last_err = None
    for cand in _direct_url_candidates(url):
        try:
            r = requests.get(cand, headers=UA, timeout=timeout, allow_redirects=True)
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}"
                continue
            if b"%PDF" in r.content[:1024]:
                return r.content, _filename_from_response(r)
            last_err = T("הקישור לא החזיר קובץ PDF (ייתכן שנדרשת התחברות או שהקובץ אינו משותף לכל מי שיש לו את הקישור)")
        except requests.RequestException as e:
            last_err = str(e)
    raise RuntimeError(last_err or T("ההורדה נכשלה"))


GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["Files.ReadWrite.All", "Sites.Read.All", "User.Read"]


class GraphClient:
    def __init__(self, client_id: str, tenant: str = "organizations"):
        if not client_id:
            raise ValueError(T("לא הוגדר Client ID. היכנס להגדרות ענן והזן את מזהה האפליקציה מ-Entra ID."))
        import msal
        self.cache = msal.SerializableTokenCache()
        if os.path.exists(TOKEN_CACHE):
            try:
                # Only the current Windows user can decrypt this cached token.
                import win32crypt
                with open(TOKEN_CACHE, "rb") as f:
                    encrypted = f.read()
                _, plain = win32crypt.CryptUnprotectData(encrypted, None, None, None, 1)
                self.cache.deserialize(plain.decode("utf-8"))
            except Exception:
                # Old plaintext caches and invalid caches are not reused.
                # Re-authenticate interactively instead of keeping a plaintext token.
                try:
                    os.remove(TOKEN_CACHE)
                except OSError:
                    pass
        self.app = msal.PublicClientApplication(
            client_id, authority=f"https://login.microsoftonline.com/{tenant}", token_cache=self.cache)
        self.token = None
        self.user = None

    def _persist(self):
        if self.cache.has_state_changed:
            # Persist only a DPAPI-protected token cache on Windows; never plaintext.
            # If protection fails, continue with an in-memory cache for this session.
            import tempfile
            tmp_path = None
            try:
                import win32crypt
                protected = win32crypt.CryptProtectData(
                    self.cache.serialize().encode("utf-8"),
                    "PDFEditorHE token cache", None, None, None, 1)
                fd, tmp_path = tempfile.mkstemp(prefix="token-", dir=APP_DIR)
                with os.fdopen(fd, "wb") as f:
                    f.write(protected)
                os.replace(tmp_path, TOKEN_CACHE)
                tmp_path = None
            except Exception:
                pass
            finally:
                if tmp_path:
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def login(self):
        result = None
        accounts = self.app.get_accounts()
        if accounts:
            result = self.app.acquire_token_silent(SCOPES, account=accounts[0])
        if not result:
            result = self.app.acquire_token_interactive(SCOPES, prompt="select_account")
        if "access_token" not in result:
            raise RuntimeError(result.get("error_description") or T("ההתחברות נכשלה"))
        self.token = result["access_token"]
        self._persist()
        me = self._get(f"{GRAPH}/me")
        self.user = me.get("displayName") or me.get("userPrincipalName")
        return self.user

    def logout(self):
        for a in self.app.get_accounts():
            self.app.remove_account(a)
        self._persist()
        try:
            os.remove(TOKEN_CACHE)
        except OSError:
            pass
        self.token = None

    def _h(self):
        return {"Authorization": f"Bearer {self.token}"}

    def _get(self, url, **kw):
        r = requests.get(url, headers=self._h(), timeout=60, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"Graph {r.status_code}: {r.text[:300]}")
        return r.json()

    def list_children(self, drive_id=None, item_id=None):
        base = f"{GRAPH}/drives/{drive_id}" if drive_id else f"{GRAPH}/me/drive"
        url = f"{base}/items/{item_id}/children" if item_id else f"{base}/root/children"
        url += "?$top=200&$select=id,name,folder,file,size,lastModifiedDateTime,parentReference,remoteItem"
        items = []
        while url:
            data = self._get(url)
            items += data.get("value", [])
            url = data.get("@odata.nextLink")
        return [self._norm(i) for i in items if self._is_relevant(i)]

    def shared_with_me(self):
        data = self._get(f"{GRAPH}/me/drive/sharedWithMe")
        return [self._norm(i) for i in data.get("value", []) if self._is_relevant(i)]

    def search(self, query):
        q = query.replace("'", "''")
        data = self._get(f"{GRAPH}/me/drive/root/search(q='{q}')?$top=100")
        return [self._norm(i) for i in data.get("value", []) if i.get("name", "").lower().endswith(".pdf")]

    def followed_sites_drives(self):
        out = []
        try:
            sites = self._get(f"{GRAPH}/me/followedSites").get("value", [])
        except RuntimeError:
            sites = []
        for s in sites:
            try:
                drives = self._get(f"{GRAPH}/sites/{s['id']}/drives").get("value", [])
            except RuntimeError:
                continue
            for d in drives:
                out.append({"name": f"{s.get('displayName', 'Site')} / {d.get('name')}",
                            "id": None, "drive_id": d["id"], "is_folder": True, "size": 0})
        return out

    @staticmethod
    def _is_relevant(i):
        ri = i.get("remoteItem") or {}
        return "folder" in i or "folder" in ri or i.get("name", "").lower().endswith(".pdf")

    @staticmethod
    def _norm(i):
        ri = i.get("remoteItem") or {}
        drive_id = (ri.get("parentReference") or {}).get("driveId") or (i.get("parentReference") or {}).get("driveId")
        return {"name": i.get("name"), "id": ri.get("id") or i.get("id"), "drive_id": drive_id,
                "is_folder": "folder" in i or "folder" in ri, "size": i.get("size", 0),
                "modified": (i.get("lastModifiedDateTime") or "")[:10]}

    def download(self, item):
        base = f"{GRAPH}/drives/{item['drive_id']}" if item.get("drive_id") else f"{GRAPH}/me/drive"
        r = requests.get(f"{base}/items/{item['id']}/content", headers=self._h(), timeout=120)
        if r.status_code >= 400:
            raise RuntimeError(T("ההורדה נכשלה") + f" ({r.status_code})")
        return r.content

    def replace_content(self, data: bytes, item):
        base = f"{GRAPH}/drives/{item['drive_id']}" if item.get("drive_id") else f"{GRAPH}/me/drive"
        r = requests.put(f"{base}/items/{item['id']}/content",
                         headers={**self._h(), "Content-Type": "application/pdf"}, data=data, timeout=300)
        if r.status_code >= 400:
            raise RuntimeError(T("השמירה נכשלה") + f" ({r.status_code}): {r.text[:200]}")
        return r.json().get("webUrl")

    def upload(self, data: bytes, name: str, drive_id=None, folder_id=None):
        base = f"{GRAPH}/drives/{drive_id}" if drive_id else f"{GRAPH}/me/drive"
        parent = f"items/{folder_id}" if folder_id else "root"
        enc = urllib.parse.quote(name)
        if len(data) < 4 * 1024 * 1024:
            r = requests.put(f"{base}/{parent}:/{enc}:/content",
                             headers={**self._h(), "Content-Type": "application/pdf"}, data=data, timeout=120)
            if r.status_code >= 400:
                raise RuntimeError(T("ההעלאה נכשלה") + f" ({r.status_code}): {r.text[:200]}")
            return r.json().get("webUrl")
        s = requests.post(f"{base}/{parent}:/{enc}:/createUploadSession", headers=self._h(),
                          json={"item": {"@microsoft.graph.conflictBehavior": "replace"}}, timeout=60)
        if s.status_code >= 400:
            raise RuntimeError(T("ההעלאה נכשלה") + f" ({s.status_code})")
        up = s.json()["uploadUrl"]
        chunk = 320 * 1024 * 16
        total, pos, res = len(data), 0, None
        while pos < total:
            end = min(pos + chunk, total) - 1
            res = requests.put(up, data=data[pos:end + 1], timeout=300, headers={
                "Content-Length": str(end - pos + 1), "Content-Range": f"bytes {pos}-{end}/{total}"})
            if res.status_code >= 400:
                raise RuntimeError(T("ההעלאה נכשלה") + f" ({res.status_code})")
            pos = end + 1
        return res.json().get("webUrl") if res is not None else None
