import base64
import json
import os
from typing import Any

from ..api import API, ApiError, authorized
from .catalog import json_body
from .control import CloudControl, admin_token
from .resources import catalog
from .telemetry import log


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    headers = {key.lower(): value for key, value in (event.get("headers") or {}).items()}
    request_id = context.aws_request_id
    try:
        content = event.get("body") or ""
        if len(content) > 12_000:
            raise ApiError(413, "Request body is too large")
        if event.get("isBase64Encoded"):
            content = base64.b64decode(content, validate=True)
        body = json.loads(content) if content else None
        api = API(catalog(), os.environ["MEDIA_BASE_URL"], control=CloudControl())
        status, payload = api.route(
            event["requestContext"]["http"]["method"], event["rawPath"].removeprefix("/api/"),
            event.get("queryStringParameters") or {}, body,
            bool(headers.get("authorization")) and authorized(headers["authorization"], admin_token()),
        )
    except ApiError as exc:
        status, payload = exc.status, {"error": str(exc), "requestId": request_id}
    except (ValueError, TypeError, OverflowError) as exc:
        status, payload = 400, {"error": str(exc), "requestId": request_id}
    except Exception as exc:
        log("request_failed", requestId=request_id, errorType=type(exc).__name__)
        status, payload = 500, {"error": "Internal server error", "requestId": request_id}
    return {"statusCode": status, "body": json_body(payload), "headers": {
        "content-type": "application/json", "cache-control": "no-store", "x-request-id": request_id,
    }}
