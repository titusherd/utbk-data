"""Test satu jurusan dulu sebelum scrape semua."""
import requests, json, sys

cookie = sys.argv[1] if len(sys.argv) > 1 else input("Paste cookie: ")

r = requests.get(
    "https://sainsin.com/api/tryout/leaderboard/major",
    params={"tryoutId": 168, "ptn": 341, "type": "jurusan", "limit": 10, "offset": 0, "jurusan": 341001},
    headers={
        "Cookie": cookie,
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    },
    timeout=15
)

print(f"Status: {r.status_code}")
print(f"Content-Type: {r.headers.get('content-type')}")
print()

try:
    data = r.json()
    print(json.dumps(data, indent=2, ensure_ascii=False)[:3000])
except:
    print(r.text[:1000])
