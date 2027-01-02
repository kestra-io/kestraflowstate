import base64, json, os, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path

HOST = os.environ.get("KESTRA_URL", "http://127.0.0.1:18080").rstrip("/")
BASE = HOST + "/api/v1/main"
TERMINAL = {"SUCCESS", "WARNING", "FAILED", "KILLED", "CANCELLED"}

def credentials():
    user = os.environ.get("KESTRA_USERNAME")
    password = os.environ.get("KESTRA_PASSWORD")
    path = os.environ.get("KESTRA_CREDENTIALS_FILE")
    if path:
        c = json.loads(Path(path).read_text())
        return c["username"], c["password"]
    if not user or not password:
        raise SystemExit("Set KESTRA_USERNAME and KESTRA_PASSWORD (or KESTRA_CREDENTIALS_FILE).")
    return user, password

def req(method, path, data=None, ctype="application/json", raw=False):
    user, password = credentials()
    headers = {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}
    if data is not None:
        headers["Content-Type"] = ctype
        if not isinstance(data, bytes):
            data = data.encode() if isinstance(data, str) else json.dumps(data).encode()
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        body = urllib.request.urlopen(request, timeout=120).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path}: {e.code} {e.read().decode(errors='replace')[:3000]}") from None
    if raw:
        return body
    if not body:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return body.decode()

def deploy(flows):
    import yaml
    for flow in flows:
        text = yaml.safe_dump(flow, sort_keys=False, allow_unicode=True, width=140)
        path = f"/flows/{flow['namespace']}/{flow['id']}"
        try:
            req("GET", path)
        except RuntimeError as e:
            if ": 404 " not in str(e):
                raise
            req("POST", "/flows", text, "application/x-yaml")
        else:
            req("PUT", path, text, "application/x-yaml")

def start(ns, flow, inputs=None):
    boundary = "----lotlock" + uuid.uuid4().hex
    parts = []
    for key, value in (inputs or {}).items():
        if isinstance(value, bool):
            value = str(value).lower()
        elif isinstance(value, (dict, list)):
            value = json.dumps(value)
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return req("POST", f"/executions/{ns}/{flow}", b"".join(parts), f"multipart/form-data; boundary={boundary}")

def wait(execution_id, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        e = req("GET", f"/executions/{execution_id}")
        if e["state"]["current"] in TERMINAL:
            e["outputs"] = req("GET", f"/outputs/executions/{execution_id}") or {}
            return e
        time.sleep(0.4)
    raise TimeoutError(f"Execution {execution_id} did not finish")

def run(ns, flow, inputs=None):
    return wait(start(ns, flow, inputs)["id"])

def download(execution_id, uri):
    # Kestra storage URIs include the execution that created the file.
    parts = uri.replace("kestra:///", "").split("/")
    owner = parts[parts.index("executions") + 1] if "executions" in parts else execution_id
    return req("GET", f"/executions/{owner}/file?path=" + urllib.parse.quote(uri, safe=""), raw=True)

def kv(ns, key):
    try:
        return req("GET", f"/namespaces/{ns}/kv/{key}")["value"]
    except RuntimeError as e:
        if ": 404 " in str(e):
            return None
        raise

def logs(execution_id):
    return req("GET", f"/logs/{execution_id}")
