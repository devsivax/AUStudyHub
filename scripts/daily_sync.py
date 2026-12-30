import datetime
import json
import os
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

TODAY = datetime.date.today().isoformat()
CATALOG_PATH = "AU_R2025_IT_Library/r2025_catalog.json"
VIDEOS_PATH = "AU_R2025_IT_Library/r2025_videos.json"
YT_API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

SUBJECT_PAGES = {
    "Sem_1": {
        "MA25C01_Applied_Calculus": ["https://www.poriyaan.in/paper/applied-calculus-109/"],
        "EN25C01_English_Essentials_I": ["https://www.poriyaan.in/paper/english-essentials-i-107/"],
        "PH25C01_Applied_Physics_I": ["https://www.poriyaan.in/paper/applied-physics-i-110/"],
        "CY25C01_Applied_Chemistry_I": ["https://www.poriyaan.in/paper/applied-chemistry-i-111/"],
        "CS25C01_Computer_Programming_C": [
            "https://www.poriyaan.in/paper/computer-programming-c-113/",
            "https://www.enggtree.com/cs25c01-computer-programming-c-lecture-notes-2025-regulation/",
        ],
    },
    "Sem_2": {
        "MA25C02_Linear_Algebra": ["https://www.poriyaan.in/paper/linear-algebra-125/"],
        "IT25201_Foundations_of_Data_Science": ["https://www.poriyaan.in/paper/foundations-of-data-science-using-python-154/"],
        "IT25202_Digital_Principles": ["https://www.poriyaan.in/paper/digital-principles-and-system-design-155/"],
    },
    "Sem_3": {
        "MA25C14_Discrete_Mathematics": ["https://www.poriyaan.in/paper/discrete-mathematics-187/"],
        "CS25C08_Data_Structures": ["https://www.poriyaan.in/paper/data-structures-188/"],
        "IT25301_Web_Technologies": ["https://www.poriyaan.in/paper/web-technologies-195/"],
    },
    "Sem_4": {
        "CS25C13_DBMS": ["https://www.poriyaan.in/paper/database-management-systems-234/"],
        "CS25C09_Java_Programming": ["https://www.poriyaan.in/paper/java-programming-190/"],
        "IT25401_Standards_in_IT": ["https://unisaathi.in/notes/anna-university/it/semester-4/standards-in-information-technology-it25401"],
        "CS25C11_Operating_Systems": ["https://www.poriyaan.in/paper/operating-systems-189/"],
    },
}

SUBJECT_QUERIES = {
    "MA25C01": "MA25C01 Applied Calculus Anna University R2025",
    "CS25C01": "CS25C01 Computer Programming C Anna University R2025",
    "PH25C01": "PH25C01 Applied Physics Anna University R2025",
    "CY25C01": "CY25C01 Applied Chemistry Anna University R2025",
    "MA25C02": "MA25C02 Linear Algebra Anna University R2025",
    "IT25201": "IT25201 Foundations of Data Science Anna University R2025",
    "MA25C14": "MA25C14 Discrete Mathematics Anna University R2025",
    "CS25C08": "CS25C08 Data Structures Anna University R2025",
    "CS25C13": "CS25C13 DBMS Anna University R2025",
    "CS25C09": "CS25C09 Java Programming Anna University R2025",
    "CS25C11": "CS25C11 Operating Systems Anna University R2025",
}


def load_json(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def classify_shelf(text: str, href: str) -> str:
    s = f"{text} {href}".lower()
    if any(k in s for k in ["question bank", "2 mark", "important", "qbank"]):
        return "Question_Bank"
    if any(k in s for k in ["question paper", "past", "nov", "apr"]):
        return "Past_Papers"
    if any(k in s for k in ["lab", "manual", "program"]):
        return "Lab_Files"
    if any(k in s for k in ["book", "textbook"]):
        return "Books"
    return "Notes"


def sync_pdfs():
    catalog = load_json(CATALOG_PATH)
    existing_urls = set()
    for sem_obj in catalog.values():
        if not isinstance(sem_obj, dict):
            continue
        for sub_obj in sem_obj.values():
            if not isinstance(sub_obj, dict):
                continue
            for items in sub_obj.values():
                if isinstance(items, list):
                    for it in items:
                        existing_urls.add(it.get("url", ""))

    added = 0
    for sem, subjects in SUBJECT_PAGES.items():
        catalog.setdefault(sem, {})
        for sub_key, urls in subjects.items():
            shelves = catalog[sem].setdefault(
                sub_key,
                {"Books": [], "Question_Bank": [], "Past_Papers": [], "Lab_Files": [], "Notes": []},
            )
            for page_url in urls:
                try:
                    r = requests.get(page_url, headers=HEADERS, timeout=15)
                    r.raise_for_status()
                except Exception as e:
                    print(f"[SKIP] {page_url}: {e}")
                    continue
                soup = BeautifulSoup(r.text, "html.parser")
                for a in soup.select("a[href]"):
                    href = urljoin(page_url, a["href"].strip())
                    if ".pdf" not in href.lower() and "drive.google.com/file/d/" not in href.lower():
                        continue
                    if href in existing_urls:
                        continue
                    label = a.get_text(" ", strip=True) or os.path.basename(urlparse(href).path)
                    shelf = classify_shelf(label, href)
                    shelves.setdefault(shelf, []).append(
                        {
                            "title": label,
                            "url": href,
                            "source": urlparse(page_url).netloc.replace("www.", ""),
                            "addedAt": TODAY,
                            "isNew": True,
                        }
                    )
                    existing_urls.add(href)
                    added += 1
    save_json(CATALOG_PATH, catalog)
    print(f"PDF sync done: +{added} new links.")


def sync_youtube():
    if not YT_API_KEY:
        print("[SKIP] YOUTUBE_API_KEY not set.")
        return
    videos = load_json(VIDEOS_PATH)
    added = 0
    for code, query in SUBJECT_QUERIES.items():
        videos.setdefault(code, [])
        seen_ids = {v.get("id") for v in videos[code]}
        try:
            r = requests.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "maxResults": 5,
                    "order": "relevance",
                    "key": YT_API_KEY,
                },
                timeout=15,
            )
            r.raise_for_status()
            items = r.json().get("items", [])
        except Exception as e:
            print(f"[YT SKIP] {code}: {e}")
            continue
        for it in items:
            vid = it.get("id", {}).get("videoId")
            snip = it.get("snippet", {})
            if not vid or vid in seen_ids:
                continue
            videos[code].append(
                {
                    "id": vid,
                    "title": snip.get("title", ""),
                    "channel": snip.get("channelTitle", ""),
                    "addedAt": TODAY,
                    "isNew": True,
                }
            )
            seen_ids.add(vid)
            added += 1
    save_json(VIDEOS_PATH, videos)
    print(f"YouTube sync done: +{added} new videos.")


if __name__ == "__main__":
    sync_pdfs()
    sync_youtube()
