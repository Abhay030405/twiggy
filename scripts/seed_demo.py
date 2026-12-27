"""Create or reset the shared demo logins listed in the README.

Usage: python scripts/seed_demo.py [base_url]   (default http://127.0.0.1:8080)

Uses only the public web API, so it works against a local stack or a live host.
Running it again resets each account's address, diet and allergies.
"""

import http.cookiejar
import json
import sys
import urllib.error
import urllib.request

PASSWORD = "TwiggyDemo-2026"
HOME = {
    "city": "Bengaluru",
    "line": "Flat 4, Lake View",
    "area": "Indiranagar",
    "pincode": "560038",
    "lat": 12.9784,
    "lng": 77.6408,
}
ACCOUNTS = [
    ("veg@twiggy.test", {"diet": "veg", "allergens": ["peanut"], "budget": 500}),
    ("jain@twiggy.test", {"diet": "jain", "allergens": ["dairy"], "budget": 400}),
    ("foodie@twiggy.test", {"diet": "nonveg", "allergens": [], "budget": 3000}),
]


def seed(base, email, prefs):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def send(method, path, body):
        request = urllib.request.Request(
            f"{base}/api/{path}",
            data=json.dumps(body).encode(),
            method=method,
            headers={"Content-Type": "application/json", "X-Twiggy": "web"},
        )
        try:
            with opener.open(request, timeout=20) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    credentials = {"email": email, "password": PASSWORD}
    status = send("POST", "signup", {"credentials": credentials, "profile": prefs})
    action = "created"
    if status == 409:
        status, action = send("POST", "login", credentials), "reset"
    if status != 200:
        raise SystemExit(f"{email}: sign-in failed with HTTP {status}")
    for method, path, body in (
        ("PUT", "address", HOME),
        ("PATCH", "profile", {**prefs, "confirmed": True}),
    ):
        if (status := send(method, path, body)) != 200:
            raise SystemExit(f"{email}: {path} failed with HTTP {status}")
    print(f"{action} {email} ({prefs['diet']}, avoids {prefs['allergens'] or 'nothing'})")


if __name__ == "__main__":
    target = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080").rstrip("/")
    for email, prefs in ACCOUNTS:
        seed(target, email, prefs)
