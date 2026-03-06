"""
Scraper leaderboard per jurusan — Sainsin tryout 168.

Usage:
    python scrape_leaderboard.py --cookie "..."
    python scrape_leaderboard.py --cookie "..." --resume
    python scrape_leaderboard.py --cookie "..." --campus 341
"""

import json, time, random, argparse, urllib.parse
from pathlib import Path
from curl_cffi import requests

BASE_DIR    = Path(__file__).parent.parent
CAMPUS_FILE = BASE_DIR / "sainsin_campus.json"
JURUSAN_DIR = BASE_DIR / "sainsin_jurusan_per_campus"
OUTPUT_FILE = BASE_DIR / "cutoff_168.json"
RAW_DIR     = BASE_DIR / "scraper" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

TRYOUT_ID = 168
API_URL   = "https://sainsin.com/api/tryout/leaderboard/major"
LIMIT     = 10   

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def human_delay(short=False):
    """Delay acak yang meniru pola baca manusia."""
    if short:
        time.sleep(random.uniform(1.5, 3.5))
    else:
        base = random.uniform(3.0, 7.0)
        if random.random() < 0.1:  
            base += random.uniform(5.0, 12.0)
        time.sleep(base)


def make_session(cookie):
    # impersonate="chrome131" → TLS fingerprint identik dengan Chrome 131
    s = requests.Session(impersonate="chrome131")
    s.headers.update({
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        "Cookie": cookie,
        "Referer": f"https://sainsin.com/tryout/{TRYOUT_ID}/result/leaderboard/major",
        "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    })
    return s


def fetch_page(session, ptn_id, jurusan_id, offset, retries=4):
    params = {
        "tryoutId": TRYOUT_ID,
        "ptn":      ptn_id,
        "type":     "jurusan",
        "limit":    LIMIT,
        "offset":   offset,
        "jurusan":  jurusan_id,
    }
    for attempt in range(retries):
        try:
            r = session.get(API_URL, params=params, timeout=20)
            if r.status_code == 429:
                wait = 30 + random.uniform(10, 20)
                print(f"\n    [429 rate-limit] tunggu {wait:.0f}s ...", flush=True)
                time.sleep(wait)
                continue
            if r.status_code != 200:
                print(f"\n    [HTTP {r.status_code}] body: {r.text[:200]!r}", flush=True)
                r.raise_for_status()
            text = r.text.strip()
            if not text:
                print(f"\n    [empty body, attempt {attempt+1}] status={r.status_code} headers={dict(r.headers)}", flush=True)
                if attempt < retries - 1:
                    wait = 15 + random.uniform(5, 10)
                    time.sleep(wait)
                    continue
                raise ValueError("Empty response after retries")
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if attempt < retries - 1:
                time.sleep(random.uniform(5, 10))
            else:
                raise e


def fetch_all(session, ptn_id, jurusan_id):
    all_rankings = []
    offset = 0

    while True:
        data = fetch_page(session, ptn_id, jurusan_id, offset)
        rankings    = data.get("rankings", [])
        total_pages = int(data.get("totalPages", 1) or 1)
        total_count = int(data.get("totalCount", 0) or 0)

        if not rankings:
            break

        all_rankings.extend(rankings)

        current_page = (offset // LIMIT) + 1
        if current_page >= total_pages or len(all_rankings) >= total_count:
            break

        offset += LIMIT
        human_delay(short=True)  

    return all_rankings


def get_cutoff(rankings, capacity):
    scores = sorted(
        [float(p["nilai_rata"]) for p in rankings if p.get("nilai_rata") is not None],
        reverse=True
    )
    if not scores:
        return None
    idx = min(capacity - 1, len(scores) - 1)
    return round(scores[idx], 3)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_output():
    if OUTPUT_FILE.exists():
        with open(OUTPUT_FILE) as f:
            return {str(r["jurusan_id"]): r for r in json.load(f)}
    return {}


def save_output(results):
    with open(OUTPUT_FILE, "w") as f:
        json.dump(list(results.values()), f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cookie",  required=True, help="Cookie dari browser DevTools")
    parser.add_argument("--resume",  action="store_true", help="Lanjut dari progress sebelumnya")
    parser.add_argument("--campus",  default=None, help="Hanya 1 kampus (campus_id)")
    args = parser.parse_args()

    session = make_session(args.cookie)

    with open(CAMPUS_FILE) as f:
        campuses = json.load(f)["data"]

    if args.campus:
        campuses = [c for c in campuses if str(c["id"]) == str(args.campus)]

    results = load_output() if args.resume else {}
    errors  = []
    n_done  = 0

    for ci, campus in enumerate(campuses):
        cid   = str(campus["id"])
        cname = campus["name"]

        jfile = JURUSAN_DIR / f"jurusan_{cid}.json"
        if not jfile.exists():
            print(f"[{ci+1}/{len(campuses)}] SKIP {cname} (file not found)")
            continue

        with open(jfile) as f:
            jurusans = json.load(f)["data"]

        print(f"\n[{ci+1}/{len(campuses)}] {cname} — {len(jurusans)} jurusan")

        for ji, j in enumerate(jurusans):
            jid      = str(j["id"])
            jname    = urllib.parse.unquote(j["name"])
            capacity = int(j.get("capacity") or 0)

            # Skip kalau sudah ada data saat --resume
            if args.resume and jid in results and results[jid].get("estimated_cutoff") is not None:
                print(f"  [{ji+1}/{len(jurusans)}] skip  {jname}")
                continue

            label = f"  [{ji+1}/{len(jurusans)}] {jname} (cap={capacity})"
            print(label + " ...", end=" ", flush=True)

            if capacity <= 0:
                results[jid] = {
                    "tryout_id": TRYOUT_ID, "ptn_id": int(cid), "ptn_name": cname,
                    "jurusan_id": int(jid), "jurusan_name": jname,
                    "capacity": capacity, "estimated_cutoff": None, "total_participants": 0,
                }
                print("skip (capacity=0)")
                continue

            try:
                rankings = fetch_all(session, cid, jid)
                cutoff   = get_cutoff(rankings, capacity)

                results[jid] = {
                    "tryout_id": TRYOUT_ID, "ptn_id": int(cid), "ptn_name": cname,
                    "jurusan_id": int(jid), "jurusan_name": jname,
                    "capacity": capacity,
                    "estimated_cutoff": cutoff,
                    "total_participants": len(rankings),
                }

                with open(RAW_DIR / f"{cid}_{jid}.json", "w") as f:
                    json.dump(rankings, f, ensure_ascii=False)

                print(f"{len(rankings)} peserta → cutoff {cutoff}")
                n_done += 1

            except Exception as e:
                print(f"ERROR: {e}")
                errors.append({"jurusan_id": jid, "name": jname, "error": str(e)})
                results[jid] = {
                    "tryout_id": TRYOUT_ID, "ptn_id": int(cid), "ptn_name": cname,
                    "jurusan_id": int(jid), "jurusan_name": jname,
                    "capacity": capacity, "estimated_cutoff": None, "total_participants": None,
                }

            # Jeda antar jurusan — natural seperti user scroll + pilih dropdown
            human_delay()

            # Auto-save tiap 15 jurusan
            if n_done > 0 and n_done % 15 == 0:
                save_output(results)

        save_output(results)

        # Jeda antar kampus — lebih panjang, seperti user berpindah universitas
        pause = random.uniform(8.0, 18.0)
        print(f"  → selesai kampus, jeda {pause:.0f}s ...")
        time.sleep(pause)

    save_output(results)

    print(f"\n{'='*55}")
    print(f"Selesai! {n_done} jurusan berhasil, {len(errors)} error")
    print(f"Output: {OUTPUT_FILE}")

    if errors:
        efile = BASE_DIR / "scraper" / "errors.json"
        with open(efile, "w") as f:
            json.dump(errors, f, indent=2, ensure_ascii=False)
        print(f"Errors: {efile}")


if __name__ == "__main__":
    main()
