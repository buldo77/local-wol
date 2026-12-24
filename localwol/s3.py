"""The four operations needed on an S3 compatible storage, signed with AWS Signature Version 4."""
import hashlib
import hmac
import http.client
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit


class S3Error(Exception):
    pass


def _sign(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def signed_headers(conf, method, path, query, body, now):
    """Headers for the request. `path` is already encoded and `query` is a dict."""
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    digest = hashlib.sha256(body).hexdigest()
    headers = {"host": urlsplit(conf["endpoint"]).netloc, "x-amz-content-sha256": digest, "x-amz-date": stamp}
    names = ";".join(sorted(headers))
    canonical = "\n".join([method, path, encode_query(query), *(f"{k}:{headers[k]}" for k in sorted(headers)), "",
                           names, digest])
    scope = f"{day}/{conf['region']}/s3/aws4_request"
    text = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = ("AWS4" + conf["secret_key"]).encode()
    for part in (day, conf["region"], "s3", "aws4_request"):
        key = _sign(key, part)
    headers["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={conf['access_key']}/{scope}, SignedHeaders={names}, "
                                f"Signature={hmac.new(key, text.encode(), hashlib.sha256).hexdigest()}")
    return headers


def encode_query(query):
    return "&".join(f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in sorted(query.items()))


def _call(conf, method, key="", query=None, body=b""):
    path, query = quote(f"/{conf['bucket']}" + (f"/{key}" if key else ""), safe="/-_.~"), query or {}
    headers = signed_headers(conf, method, path, query, body, datetime.now(timezone.utc))
    headers["Content-Type"] = "application/octet-stream"
    url = conf["endpoint"] + path + (f"?{encode_query(query)}" if query else "")
    request = urllib.request.Request(url, data=body if method == "PUT" else None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        try:
            answer = ET.fromstring(exc.read(65536))
            text = ": ".join(filter(None, (answer.findtext(f"{{*}}{t}") or answer.findtext(t)
                                           for t in ("Code", "Message"))))
        except ET.ParseError:
            text = ""
        raise S3Error(text or f"HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise S3Error(str(getattr(exc, "reason", exc))) from None


def put(conf, key, body):
    _call(conf, "PUT", key, body=body)


def delete(conf, key):
    _call(conf, "DELETE", key)


def names(conf, prefix):
    """Names of the objects directly under the prefix, without it."""
    found, token = [], None
    while True:
        query = {"list-type": "2", "prefix": prefix, "delimiter": "/"}
        if token:
            query["continuation-token"] = token
        try:
            answer = ET.fromstring(_call(conf, "GET", query=query))
        except ET.ParseError:
            raise S3Error("The answer is not the one of an S3 storage") from None
        found += [item.text[len(prefix):] for item in answer.iterfind("{*}Contents/{*}Key")]
        token = answer.findtext("{*}NextContinuationToken")
        if not token:
            return found
