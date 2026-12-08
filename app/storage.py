import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from flask import url_for


_BUCKETS = {"events", "profiles"}


def _storage_config():
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if bool(url) != bool(key):
        raise RuntimeError("Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY juntos.")
    return url, key


def _validate_path(bucket, filename):
    if bucket not in _BUCKETS or not filename or Path(filename).name != filename:
        raise ValueError("Caminho de arquivo inválido.")


def _storage_request(url, key, method, data=None, content_type=None):
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
    }
    if method == "POST":
        headers["x-upsert"] = "true"
    if content_type:
        headers["Content-Type"] = content_type
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=20):
            return
    except HTTPError as error:
        raise RuntimeError(
            f"Armazenamento remoto respondeu com HTTP {error.code}."
        ) from error
    except URLError as error:
        raise RuntimeError("Não foi possível acessar o armazenamento remoto.") from error
    except TimeoutError as error:
        raise RuntimeError("O armazenamento remoto excedeu o tempo limite.") from error


def save_image(bucket, filename, image_data):
    _validate_path(bucket, filename)
    url, key = _storage_config()
    if url:
        object_url = f"{url}/storage/v1/object/{bucket}/{quote(filename, safe='')}"
        _storage_request(
            object_url,
            key,
            "POST",
            data=image_data,
            content_type="image/webp",
        )
        return

    upload_directory = Path(__file__).parent / "static" / "uploads" / bucket
    upload_directory.mkdir(parents=True, exist_ok=True)
    (upload_directory / filename).write_bytes(image_data)


def delete_image(bucket, filename):
    if not filename:
        return
    _validate_path(bucket, filename)
    url, key = _storage_config()
    if url:
        object_url = f"{url}/storage/v1/object/{bucket}"
        data = json.dumps({"prefixes": [filename]}).encode("utf-8")
        _storage_request(object_url, key, "DELETE", data, "application/json")
        return

    image_path = Path(__file__).parent / "static" / "uploads" / bucket / filename
    try:
        image_path.unlink()
    except FileNotFoundError:
        pass


def image_url(bucket, filename):
    _validate_path(bucket, filename)
    url, _ = _storage_config()
    if url:
        return f"{url}/storage/v1/object/public/{bucket}/{quote(filename, safe='')}"
    return url_for("static", filename=f"uploads/{bucket}/{filename}")
