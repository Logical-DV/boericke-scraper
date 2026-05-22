# Boericke Homoeopathic Materia Medica Scraper

A Python web scraper that collects all remedy data from Boericke's Materia Medica and outputs a clean structured boericke_remedies.json file.

## Setup

1. Install Python 3.9+
2. Run: pip install -r requirements.txt

## Run

python scraper.py

## Output

Saves 700+ remedies to boericke_remedies.json with fields: abbreviation, full_name, common_name, source_url, letter, general, sections, relationships.

## Files

- scraper.py - Main scraper script
- requirements.txt - Dependencies
- boericke_remedies.json - Full output
- sample_output.json - 5 remedy sample
- failed_urls.txt - Failed URLs log
