"""
Boericke's Homoeopathic Materia Medica Scraper
Scrapes http://homeoint.org/books/boericmm/ and outputs boericke_remedies.json
"""

import json
import time
import re
import os
import logging
from typing import Optional
import requests
from bs4 import BeautifulSoup

# ── Setup logging ──────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

BASE_URL = "http://homeoint.org/books/boericmm/"
OUTPUT_FILE = "boericke_remedies.json"
FAILED_FILE = "failed_urls.txt"
DELAY = 0.75  # seconds between requests


# ── Helper ─────────────────────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    """Strip extra whitespace and newlines from a string."""
    return re.sub(r"\s+", " ", text).strip()


def fetch_page(url: str, session: requests.Session) -> Optional[BeautifulSoup]:
    """
    Fetch a URL and return a BeautifulSoup object.

    Args:
        url: The URL to fetch.
        session: A requests Session object (for connection reuse).

    Returns:
        A BeautifulSoup object if successful, None if the request failed.
    """
    try:
        response = session.get(url, timeout=15)
        response.raise_for_status()
        # homeoint.org uses latin-1 encoding
        response.encoding = response.apparent_encoding or "latin-1"
        return BeautifulSoup(response.text, "html.parser")
    except requests.RequestException as e:
        logger.warning(f"  ✗ Failed to fetch {url}: {e}")
        with open(FAILED_FILE, "a") as f:
            f.write(url + "\n")
        return None


# ── Step 1: Fetch letter index page ────────────────────────────────────────────

def fetch_letter_index(letter: str, session: requests.Session) -> Optional[BeautifulSoup]:
    """
    Fetch the index page for a given letter (e.g., 'a' → a.htm).

    Args:
        letter: A single lowercase letter (a–z).
        session: A requests Session object.

    Returns:
        A BeautifulSoup object for the letter index page, or None on failure.
    """
    url = BASE_URL + f"{letter}.htm"
    return fetch_page(url, session)


# ── Step 2: Parse remedy links from letter index ────────────────────────────────

def parse_remedy_links(soup: BeautifulSoup, letter: str) -> list[dict]:
    """
    Extract all remedy abbreviations and their page URLs from a letter index page.

    Args:
        soup: BeautifulSoup of the letter index page.
        letter: The uppercase letter (e.g., 'A').

    Returns:
        A list of dicts with keys 'abbreviation', 'url', 'letter'.
    """
    remedies = []
    # Remedy links live inside <blockquote> tags
    blockquotes = soup.find_all("blockquote")

    for bq in blockquotes:
        for a_tag in bq.find_all("a", href=True):
            href = a_tag["href"].strip()
            abbr = clean_text(a_tag.get_text())
            if not abbr or not href:
                continue
            # Build absolute URL
            if href.startswith("http"):
                full_url = href
            else:
                # href is something like "a/abies-c.htm"
                full_url = BASE_URL + href.lstrip("/")
            remedies.append({
                "abbreviation": abbr.upper(),
                "url": full_url,
                "letter": letter.upper(),
            })

    return remedies


# ── Step 3: Scrape individual remedy page ──────────────────────────────────────

def scrape_remedy_page(abbr: str, url: str, letter: str, session: requests.Session) -> Optional[dict]:
    """
    Scrape a single remedy page and return a structured dict.

    Args:
        abbr: The remedy abbreviation (e.g., 'ABIES-C').
        url: The URL of the remedy page.
        letter: The uppercase letter this remedy belongs to.
        session: A requests Session object.

    Returns:
        A dict matching the required JSON schema, or None if the page fails.
    """
    soup = fetch_page(url, session)
    if soup is None:
        return None

    # ── Full name & common name ────────────────────────────────────────────────
    full_name = ""
    common_name = None

    # The heading is usually in a <b> or <h1>/<h2> near the top, or plain text
    # Strategy: grab the first meaningful <b> tag that looks like a Latin name
    body_text = soup.get_text(separator="\n")
    lines = [l.strip() for l in body_text.splitlines() if l.strip()]

    # First non-empty line is usually the full name
    if lines:
        full_name = clean_text(lines[0])

    # Common name is usually in parentheses on the first or second line
    for line in lines[:5]:
        match = re.search(r"\(([^)]+)\)", line)
        if match:
            common_name = clean_text(match.group(1))
            break

    # If common name is embedded in full_name string, split it out
    cn_match = re.search(r"\(([^)]+)\)", full_name)
    if cn_match:
        common_name = clean_text(cn_match.group(1))
        full_name = clean_text(full_name[:cn_match.start()])

    # ── General text & sections ────────────────────────────────────────────────
    # On remedy pages, section headings appear as <b>Head.--</b> etc.
    # We walk through the page's text nodes, splitting on <b> headings.

    general_parts = []
    sections: dict[str, str] = {}
    relationships: Optional[str] = None

    current_section: Optional[str] = None
    current_parts: list[str] = []

    # We'll iterate over the body tag's children at the top level
    body = soup.find("body") or soup

    def flush_section():
        """Save the current accumulated text into the right bucket."""
        nonlocal current_section, current_parts, relationships
        text = clean_text(" ".join(current_parts))
        if not text:
            return
        if current_section is None:
            general_parts.append(text)
        elif current_section.lower() in ("relationships", "relationship"):
            relationships = text
        else:
            # Merge with existing section text if already present
            if current_section in sections:
                sections[current_section] += " " + text
            else:
                sections[current_section] = text
        current_parts = []

    def is_section_heading(tag) -> Optional[str]:
        """
        Detect if a <b> tag is a section heading like 'Head.--' or 'Stomach.--'.
        Returns the cleaned section name, or None if it's not a heading.
        """
        text = tag.get_text().strip()
        # Headings look like: "Head.--" / "Mind." / "Dose." / "Relationships."
        match = re.match(r"^([A-Z][A-Za-z\s]{1,30?}?)[\.\-]+\s*$", text)
        if match:
            return clean_text(match.group(1))
        # Also catch plain capitalised words like "Dose" as headings
        if re.match(r"^[A-Z][a-z]{2,20}\.?$", text):
            return text.rstrip(".")
        return None

    # Walk all descendants in document order
    for element in body.descendants:
        if element.name == "b":
            heading = is_section_heading(element)
            if heading:
                flush_section()
                current_section = heading
                current_parts = []
                continue
        if hasattr(element, "name") and element.name in (
            "b", "i", "a", "p", "br", "td", "tr", "table",
            "blockquote", "ul", "li", "div", "span", "font",
            "h1", "h2", "h3", "h4",
        ):
            continue  # skip tag nodes; we want NavigableString text
        # It's a text node
        text = str(element)
        text_clean = clean_text(text)
        if text_clean:
            current_parts.append(text_clean)

    flush_section()  # save the last section

    general = clean_text(" ".join(general_parts))

    # Remove the full_name / common_name from the start of general if repeated
    if full_name and general.startswith(full_name):
        general = clean_text(general[len(full_name):])
    if common_name and general.startswith(common_name):
        general = clean_text(general[len(common_name):])
    if common_name and general.startswith(f"({common_name})"):
        general = clean_text(general[len(f"({common_name})"):])

    # Separate Relationships out of sections if it ended up there
    for key in list(sections.keys()):
        if key.lower() in ("relationships", "relationship"):
            relationships = sections.pop(key)
            break

    return {
        "abbreviation": abbr,
        "full_name": full_name,
        "common_name": common_name,
        "source_url": url,
        "letter": letter,
        "general": general,
        "sections": sections,
        "relationships": relationships,
    }


# ── Step 4: Load / save output ─────────────────────────────────────────────────

def load_existing_output() -> tuple[list[dict], set[str]]:
    """
    Load already-scraped remedies from disk (for resumability).

    Returns:
        A tuple of (list of remedy dicts, set of already-scraped URLs).
    """
    if not os.path.exists(OUTPUT_FILE):
        return [], set()
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    scraped_urls = {r["source_url"] for r in data}
    return data, scraped_urls


def save_output(remedies: list[dict]) -> None:
    """
    Write the remedies list to boericke_remedies.json.

    Args:
        remedies: List of remedy dicts to save.
    """
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(remedies, f, ensure_ascii=False, indent=2)


# ── Main orchestrator ──────────────────────────────────────────────────────────

def main() -> None:
    """
    Main entry point. Crawls all 26 letter pages, collects remedy links,
    scrapes each remedy page, and writes boericke_remedies.json.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": "boericke-scraper/1.0 (research use)"})

    # Resume support
    remedies, scraped_urls = load_existing_output()
    logger.info(f"Resuming — {len(remedies)} remedies already scraped.\n")

    letters = "abcdefghijklmnopqrstuvwxyz"

    for letter in letters:
        logger.info(f"\n{'='*50}")
        logger.info(f"  Processing letter: {letter.upper()}")
        logger.info(f"{'='*50}")

        soup = fetch_letter_index(letter, session)
        if soup is None:
            logger.warning(f"  Skipping letter {letter.upper()} — index page failed.")
            continue
        time.sleep(DELAY)

        links = parse_remedy_links(soup, letter)
        total = len(links)
        logger.info(f"  Found {total} remedies for letter {letter.upper()}")

        for idx, link in enumerate(links, 1):
            url = link["url"]
            abbr = link["abbreviation"]

            if url in scraped_urls:
                logger.info(f"  [SKIP] {abbr} already scraped.")
                continue

            remedy = scrape_remedy_page(abbr, url, letter.upper(), session)
            if remedy:
                remedies.append(remedy)
                scraped_urls.add(url)
                logger.info(f"  [{letter.upper()}] Scraped {idx}/{total} - {remedy['full_name']}")
                # Save after every remedy so progress isn't lost on crash
                save_output(remedies)
            else:
                logger.warning(f"  [{letter.upper()}] FAILED {idx}/{total} - {abbr} — logged to {FAILED_FILE}")

            time.sleep(DELAY)

    logger.info(f"\n✅ Done! {len(remedies)} remedies saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
