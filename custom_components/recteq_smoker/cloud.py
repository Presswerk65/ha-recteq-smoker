"""One-time login to the recteq cloud to read the local key.

Protocol and app constants are derived from
https://github.com/macsux/homeassistant-recteq (MIT, Andrew Stakhov).
Contains no Home Assistant code. Credentials are never stored.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import gzip
import hashlib
import hmac
import json
import os
import time
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import requests

REGIONS = {
    "us": "https://a1.tuyaus.com/api.json",
    "eu": "https://a1.tuyaeu.com/api.json",
}
DEFAULT_COUNTRY = {"us": "1", "eu": "41"}

# Constants of the official app, identical for every install, not user secrets.
CLIENT_ID = "njwdwq5wmu8d3qc8ytvm"
HMAC_KEY = "_".join(
    (
        "com.ym.rectecgrill",
        "A9:84:0A:7A:2A:D8:3A:AE:27:60:4F:CD:C6:B1:8C:3D:"
        "4D:99:A3:E2:AB:5A:56:F6:8C:A0:08:BD:FC:19:A7:DF",
        "w7fcnn4p5ksyxyyrmctpxjqqk9fevmyh",
        "cyc74gcu73dpqsryh4aqn8pqe9n5e5nm",
    )
)
APP_VERSION = "2.2.4"

# Only these request fields take part in the signature.
SIGNED_FIELDS = {
    "a", "v", "lat", "lon", "lang", "deviceId", "appVersion", "ttid",
    "isH5", "h5Token", "os", "clientId", "postData", "time", "requestId",
    "et", "n4h5", "sid", "chKey", "sp",
}  # fmt: skip


class CloudError(Exception):
    """The cloud rejected a request or could not be reached."""


@dataclass
class CloudDevice:
    """One device of the account."""

    name: str
    device_id: str
    local_key: str


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def _hmac(key: str, message: str) -> str:
    return hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest()


def sign(params: dict[str, str]) -> str:
    """Sign a request."""
    parts = []
    for key in sorted(params):
        value = params[key]
        if key not in SIGNED_FIELDS or not value:
            continue
        if key == "postData":
            # Tuya signs a shuffled MD5 of the body instead of the body itself.
            digest = _md5(value)
            value = digest[8:16] + digest[:8] + digest[24:] + digest[16:24]
        parts.append(f"{key}={value}")
    return _hmac(HMAC_KEY, "||".join(parts))


def payload_key(request_id: str, ecode: str | None) -> bytes:
    """Derive the AES key of one request."""
    message = f"{HMAC_KEY}_{ecode}" if ecode else HMAC_KEY
    return _hmac(request_id, message)[:16].encode()


def encrypt(key: bytes, plaintext: bytes) -> str:
    """Encrypt a payload."""
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, plaintext, None)).decode()


def decrypt(key: bytes, encoded: str) -> bytes:
    """Decrypt a payload and unpack it if necessary."""
    blob = base64.b64decode(encoded)
    plaintext = AESGCM(key).decrypt(blob[:12], blob[12:], None)
    return gzip.decompress(plaintext) if plaintext[:2] == b"\x1f\x8b" else plaintext


class RecteqCloud:
    """Blocking client for the API used by the recteq app."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._install_id = uuid.uuid4().hex
        self._sid: str | None = None
        self._ecode: str | None = None

    def _call(self, api: str, version: str, data: dict, **extra: str):
        request_id = uuid.uuid4().hex
        params = {
            "a": api,
            "v": version,
            "clientId": CLIENT_ID,
            "os": "Android",
            "lang": "en_US",
            "appVersion": APP_VERSION,
            "sdkVersion": "5.8.0",
            "deviceCoreVersion": "5.5.0",
            "ttid": "android",
            "osSystem": "16",
            "platform": "sdk_gphone64_x86_64",
            "deviceId": self._install_id,
            "requestId": request_id,
            "time": str(int(time.time())),
            "chKey": "babb361a",
            "channel": "sdk",
            "timeZoneId": "Europe/Zurich",
            "bizData": '{"customDomainSupport":"1"}',
            "et": "3",
            "sp": "1",
            "cp": "gzip",
            **extra,
        }
        if self._sid:
            params["sid"] = self._sid
        key = payload_key(request_id, self._ecode)
        params["postData"] = encrypt(key, json.dumps(data, separators=(",", ":")).encode())
        params["sign"] = sign(params)
        try:
            response = requests.post(
                self._url,
                data=params,
                headers={"User-Agent": f"ThingClips/{APP_VERSION}"},
                timeout=15,
            )
            response.raise_for_status()
            body = response.json()
            if isinstance(body.get("result"), str):
                decoded = json.loads(decrypt(key, body["result"]))
                # The success/error envelope is usually inside the encrypted payload.
                if isinstance(decoded, dict) and "success" in decoded:
                    body = decoded
                else:
                    body = {"success": True, "result": decoded}
        except requests.RequestException as exc:
            raise CloudError(f"connection failed: {type(exc).__name__}") from exc
        except (ValueError, AttributeError, InvalidTag) as exc:
            raise CloudError("response could not be decoded") from exc
        if not body.get("success"):
            raise CloudError(f"{body.get('errorCode')}: {body.get('errorMsg')}")
        return body.get("result")

    def login(self, email: str, password: str, country_code: str) -> None:
        """Log in with the account of the recteq app."""
        result = self._call(
            "thing.m.user.email.password.login",
            "3.0",
            {
                "countryCode": country_code,
                "email": email,
                "passwd": _md5(password),
                "token": "",
                "ifencrypt": 0,
                "options": '{"group": 1}',
            },
        )
        if not result or not result.get("sid"):
            raise CloudError("login response contains no session")
        self._sid, self._ecode = result["sid"], result.get("ecode")

    def devices(self) -> list[CloudDevice]:
        """Return all devices of the account that have a local key."""
        found: dict[str, CloudDevice] = {}
        for home in self._call("tuya.m.location.list", "2.0", {}) or []:
            if not (gid := home.get("groupId") or home.get("gid")):
                continue
            # gid has to be a request parameter, not part of the encrypted body.
            for raw in self._call("tuya.m.my.group.device.list", "1.0", {}, gid=str(gid)) or []:
                device_id = raw.get("devId")
                if not device_id or device_id in found:
                    continue
                key = raw.get("localKey") or (
                    self._call("thing.m.device.get", "4.1", {"devId": device_id}) or {}
                ).get("localKey")
                if key:
                    name = (raw.get("name") or "").strip() or device_id
                    found[device_id] = CloudDevice(name, device_id, key)
        return list(found.values())


def fetch_devices(
    email: str, password: str, region: str = "auto", country_code: str | None = None
) -> list[CloudDevice]:
    """Log in once per data centre until one accepts the account."""
    errors = []
    for name in REGIONS if region == "auto" else (region,):
        cloud = RecteqCloud(REGIONS[name])
        try:
            cloud.login(email, password, country_code or DEFAULT_COUNTRY[name])
        except CloudError as exc:
            errors.append(f"{name}: {exc}")
        else:
            return cloud.devices()
    raise CloudError("; ".join(errors))
