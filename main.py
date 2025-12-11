#!/usr/bin/env python3
"""
Universal IndexNow Sitemap Submitter

- Recursively walks through sitemap indexes and sitemap files
- Collects all page URLs for a given site
- Submits them to the IndexNow API in batches
- Automatically ensures that the 'requests' library is installed
"""

import subprocess
import sys
import json
import xml.etree.ElementTree as ET
from urllib.parse import urlparse
from typing import List, Optional, Set


# ==========================
#   AUTO-INSTALL REQUESTS
# ==========================

def ensure_requests_installed():
    """
    Ensures that the 'requests' library is available.
    - Tries to import 'requests'
    - If not installed, attempts to install it using:
        python -m pip install requests
    - If installation fails, exits the script with an error message.
    """
    try:
        import requests  # type: ignore
        return requests
    except ImportError:
        print("The 'requests' library is not installed. Attempting to install it...")
        try:
            subprocess.check_call([
                sys.executable,
                "-m",
                "pip",
                "install",
                "requests"
            ])
        except Exception as e:
            print("Failed to install 'requests':", e)
            print("Please install it manually:")
            print("    pip install requests")
            sys.exit(1)

        # Retry import
        try:
            import requests  # type: ignore
            print("'requests' installed successfully.")
            return requests
        except ImportError:
            print("Unexpected error: 'requests' still cannot be imported.")
            sys.exit(1)


# Single global instance of requests for the whole script
requests = ensure_requests_installed()


# ==========================
#        CONFIGURATION
# ==========================

# 1) Your IndexNow key (the content of the .txt key file)
INDEXNOW_KEY: str = "PUT_YOUR_INDEXNOW_KEY_CONTENT_HERE"

# 2) Root sitemap URL of your website
#    Example: "https://www.example.com/sitemap.xml"
ROOT_SITEMAP_URL: str = "https://www.example.com/sitemap.xml"

# 3) Site host (domain) to filter URLs by:
#    - Set to None to auto-detect from ROOT_SITEMAP_URL, OR
#    - Set explicitly, e.g. "www.example.com" or "example.com"
SITE_HOST: Optional[str] = None

# 4) Optional: direct URL of the key file.
#    If None, it will be built as:
#       https://<host>/<INDEXNOW_KEY>.txt
KEY_FILE_URL: Optional[str] = None

# 5) Maximum number of URLs per single IndexNow request (IndexNow allows up to 1000)
MAX_URLS_PER_REQUEST: int = 1000

# 6) IndexNow endpoint (usually you do not need to change this)
INDEXNOW_ENDPOINT: str = "https://api.indexnow.org/indexnow"


# ==========================
#        IMPLEMENTATION
# ==========================

def get_site_host() -> str:
    """
    Returns the host used for URL filtering.
    If SITE_HOST is set, it is used directly.
    Otherwise the host is parsed from ROOT_SITEMAP_URL.
    """
    if SITE_HOST:
        return SITE_HOST
    parsed = urlparse(ROOT_SITEMAP_URL)
    return parsed.netloc


def get_key_file_url() -> str:
    """
    Returns the URL of the IndexNow key file.
    If KEY_FILE_URL is set, it is used directly.
    Otherwise it is constructed as:
        <scheme>://<host>/<INDEXNOW_KEY>.txt
    """
    if KEY_FILE_URL:
        return KEY_FILE_URL
    parsed = urlparse(ROOT_SITEMAP_URL)
    scheme = parsed.scheme or "https"
    host = parsed.netloc
    return f"{scheme}://{host}/{INDEXNOW_KEY}.txt"


def find_child_with_suffix(elem: ET.Element, suffix: str) -> Optional[ET.Element]:
    """
    Finds the first child element whose tag ends with the given suffix.
    This ignores XML namespaces (e.g. '{http://...}loc').
    """
    for child in elem:
        if child.tag.endswith(suffix):
            return child
    return None


def fetch_sitemap(url: str) -> Optional[ET.Element]:
    """
    Downloads and parses a sitemap URL into an XML element.
    Returns None if the content cannot be downloaded or is not valid XML.
    """
    print(f"Fetching sitemap: {url}")
    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"Failed to download sitemap {url}: {e}")
        return None

    try:
        return ET.fromstring(resp.content)
    except ET.ParseError as e:
        print(f"Skipping {url}: response is not valid XML ({e})")
        return None


def collect_urls_from_sitemap(
    url: str,
    seen_sitemaps: Optional[Set[str]] = None
) -> List[str]:
    """
    Recursively traverses sitemap indexes and sitemap files and
    returns a list of all page URLs (<url><loc>...</loc></url>).

    It supports:
    - <sitemapindex> containing <sitemap><loc>URL</loc></sitemap>
      (including URLs like /sitemap/foodstuff/0 without .xml),
    - <urlset> containing <url><loc>URL</loc></url>.
    """
    if seen_sitemaps is None:
        seen_sitemaps = set()

    if url in seen_sitemaps:
        return []

    seen_sitemaps.add(url)

    root = fetch_sitemap(url)
    if root is None:
        return []

    urls: List[str] = []
    tag = root.tag.lower()

    if tag.endswith("sitemapindex"):
        # Sitemap index: contains <sitemap><loc>child sitemap URL</loc></sitemap>
        for sitemap_el in root:
            if not sitemap_el.tag.endswith("sitemap"):
                continue
            loc_el = find_child_with_suffix(sitemap_el, "loc")
            if loc_el is None or not loc_el.text:
                continue

            child_sitemap_url = loc_el.text.strip()
            # Recursively traverse this child sitemap URL
            urls.extend(collect_urls_from_sitemap(child_sitemap_url, seen_sitemaps))

    elif tag.endswith("urlset"):
        # Regular sitemap: contains <url><loc>page URL</loc></url>
        site_host = get_site_host()
        for url_el in root:
            if not url_el.tag.endswith("url"):
                continue
            loc_el = find_child_with_suffix(url_el, "loc")
            if loc_el is None or not loc_el.text:
                continue

            page_url = loc_el.text.strip()
            parsed = urlparse(page_url)

            # Filter URLs that belong to the same site host.
            # Using endswith() allows "example.com" to also match "www.example.com"
            # if you configure SITE_HOST = "example.com".
            if parsed.netloc and parsed.netloc.endswith(site_host):
                urls.append(page_url)

    else:
        print(f"Unknown root element in {url}: {root.tag}")

    return urls


def send_to_indexnow(urls: List[str]) -> None:
    """
    Sends the list of URLs to the IndexNow endpoint in batches.
    """
    if not urls:
        print("No URLs to send. Exiting.")
        return

    headers = {"Content-Type": "application/json"}

    host = get_site_host()
    key_location = get_key_file_url()

    total = len(urls)
    print(f"Found {total} URLs, sending them to IndexNow...")

    for start in range(0, total, MAX_URLS_PER_REQUEST):
        batch = urls[start:start + MAX_URLS_PER_REQUEST]
        payload = {
            "host": host,
            "key": INDEXNOW_KEY,
            "keyLocation": key_location,
            "urlList": batch,
        }

        try:
            response = requests.post(
                INDEXNOW_ENDPOINT,
                data=json.dumps(payload),
                headers=headers,
                timeout=30
            )
        except requests.RequestException as e:
            print(f"Error while sending batch {start + 1}–{start + len(batch)}: {e}")
            continue

        print(f"Batch {start + 1}–{start + len(batch)}: HTTP {response.status_code}")
        print("Response body:", response.text)


def main() -> None:
    host = get_site_host()
    key_location = get_key_file_url()

    print("=== IndexNow Sitemap Submitter ===")
    print(f"Site host:         {host}")
    print(f"Root sitemap URL:  {ROOT_SITEMAP_URL}")
    print(f"Key file URL:      {key_location}")
    print()

    all_urls = collect_urls_from_sitemap(ROOT_SITEMAP_URL)

    # Remove duplicates and sort (optional)
    unique_urls = sorted(set(all_urls))
    print()
    print(f"Total unique URLs collected: {len(unique_urls)}")
    for u in unique_urls:
        print(u)

    print()
    send_to_indexnow(unique_urls)


if __name__ == "__main__":
    main()
