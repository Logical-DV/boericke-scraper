# Boericke Homoeopathic Materia Medica Scraper

## Why I built this

This was built as part of an internship assignment for jarvis.care, a startup building an AI-powered assistant for homeopathic doctors. The goal was simple — take an old book sitting on a website and turn it into clean, structured data that an AI can actually use.

Boericke's Materia Medica has been used by homeopathic practitioners for over 100 years. It covers 700+ remedies, each with detailed symptom profiles across different organ systems. Getting this into JSON format is the first step toward building a smart remedy search and case analysis engine.

## What the scraper does

It reads the entire book from homeoint.org, letter by letter, remedy by remedy. For each remedy it pulls out the name, the common name, a general description, all the organ system sections like Head, Stomach, Heart, Fever, and the relationships to other remedies. Everything gets saved into one clean JSON file.

If the script crashes or loses internet halfway through, you can just run it again. It remembers what it already scraped and picks up from where it left off.

## How to run it

Make sure you have Python 3.9 or above installed. Then run:

pip install -r requirements.txt
python scraper.py

You will see live progress in the terminal as each remedy gets scraped. The full run takes around 15 to 20 minutes since it waits a little between each request to be respectful to the server.

## The output

711 remedies saved to boericke_remedies.json. Each one looks like this:

{
  abbreviation: ACON,
  full_name: ACONITUM NAPELLUS,
  common_name: Monkshood,
  letter: A,
  general: A state of fear and anxiety...,
  sections: { Mind, Head, Stomach, Fever, Dose ... },
  relationships: Compare Coff, Cham, Bell
}

## Files

- scraper.py — does all the work
- requirements.txt — two libraries, requests and beautifulsoup4
- boericke_remedies.json — the full dataset, all 711 remedies
- sample_output.json — 5 remedies if you just want a quick look
- failed_urls.txt — log of any pages that failed to load
