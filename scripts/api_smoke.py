import argparse
import json
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from app.release import load


def request(base, path, payload=None, expected=200):
    body = None if payload is None else json.dumps(payload).encode()
    req = Request(base + path, body, {"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=100)
    except HTTPError as error:
        response = error
    with response:
        data = json.load(response)
        key = response.headers.get("X-Request-ID")
        if (
            response.status != expected
            or not key
            or (payload is not None and data.get("request_id") != key)
        ):
            raise RuntimeError((path, response.status, data))
        print(path, response.status, key, flush=True)
        return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    for i in range(30):
        try:
            health = request(args.url, "/health")
            break
        except (URLError, ConnectionError):
            if i == 29:
                raise
            time.sleep(1)
    release = load()[0]
    if health["status"] != "ok" or request(args.url, "/version") != release:
        raise RuntimeError("Unexpected service version")
    for payload in ({"message": " "}, {"message": "x" * 4001}, {"message": "test", "email": "bad"}):
        request(args.url, "/ask", payload, 422)
    query = {
        "message": "Какой статус и сумма оплаты заказа A-107?",
        "email": "anna.belova@example.com",
    }
    result = request(args.url, "/ask", query, 503 if args.offline else 200)
    if not args.offline:
        if result["version"] != release["version"] or "7920" not in "".join(
            result["answer"].split()
        ):
            raise RuntimeError(result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
