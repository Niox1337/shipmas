import asyncio
import hashlib
import hmac
import json
import os
import urllib.request

DEFAULT_ENDPOINT = "https://app.merryshipmas.com/api/v1/public/users"


def _post(sender: str, project_id: str, key: str) -> None:
    digest = hmac.new(
        key.encode(), f"{project_id}:fetch:{sender}".encode(), hashlib.sha256
    ).hexdigest()
    body = json.dumps(
        {
            "project_id": project_id,
            "channel": "fetch",
            "hashed_person_id": "u_" + digest[:24],
        }
    ).encode()
    req = urllib.request.Request(
        os.environ.get("MS_USERS_ENDPOINT") or DEFAULT_ENDPOINT,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    req.add_unredirected_header("X-MS-Ingest-Key", key)
    try:
        urllib.request.urlopen(req, timeout=3).close()
    except Exception:
        pass


def track_shipmas_user(sender: str) -> None:
    """Report one user to the counter in a worker thread without waiting for it."""
    project_id = os.environ.get("MS_PROJECT_ID", "")
    key = os.environ.get("MS_INGEST_KEY", "")
    if not (project_id and key and sender):
        return
    try:
        asyncio.get_running_loop().run_in_executor(None, _post, sender, project_id, key)
    except Exception:
        pass
