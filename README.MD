# 📱 App Store Scraper

Dual Scrapy spiders for the **Apple App Store** (`macprice.py`) and **Google Play Store** (`playprice.py`) that scrape full app metadata in English and German, with API-backed deduplication, suggestion-chain crawling, and multi-format export.

---

## Features

### Shared
- 🌍 **Bilingual extraction** — English and German (`en` / `de`) with locale-aware label maps
- 🔁 **Deduplication** — fetches already-processed URLs from a remote API on startup; skips known apps, visits them only to mine further suggestions
- 🔗 **Suggestion-chain crawling** — follows app suggestion links to discover new apps until the target count is reached
- 🛑 **Configurable limit** — set `max_apps` via CLI argument; spider closes immediately when reached
- ☁️ **Remote API upload** — posts scraped data and app images to a configured backend API
- 📂 **Exist-file fallback** — if the API is unreachable, loads/saves processed URLs from `exist.txt` / `exist1.txt`

### Apple App Store (`macprice.py` → spider `app`)
- Selenium-powered rendering for JavaScript-heavy pages
- Extracts: name, subtitle, developer, ratings, reviews, size, category, age rating, languages, price, in-app purchases, capabilities, platforms, description, website, privacy policy, logo image, updated date
- Saves output to `scraped_apps.json` and `scraped_apps1.xlsx` after every item

### Google Play Store (`playprice.py` → spider `play122`)
- Pure Scrapy (no Selenium)
- Extracts: name, developer, ratings, reviews, downloads, price, category, platforms/compatibility, short description, full description, in-app purchases, privacy policy, updated date, screenshot images
- Exports timestamped `playstore_apps_<timestamp>.csv` and styled `playstore_apps_<timestamp>.xlsx` on close

---

## Requirements

- Python 3.8+
- Google Chrome + ChromeDriver (Apple spider only)

Install all dependencies:

```bash
pip install -r requirements.txt
```

Or use the included batch runners (Windows):

```bash
runner.bat     # Apple App Store
runner1.bat    # Google Play Store
```

---

## Configuration

### `.env` File

Create a `.env` file in the project root (see `_env` for the template):

```env
PLAYSTORE_USERNAME=your_username
PLAYSTORE_PASSWORD=your_password
```

These credentials authenticate against the backend API for URL tracking and data upload.

### Start URLs

Edit the `start_urls` list in each spider to set your initial app URLs:

- **Apple:** `macprice.py` → `start_urls`
- **Play:** `playprice.py` → `start_urls`

---

## Usage

### Apple App Store

```bash
scrapy crawl app
```

With a custom app limit:

```bash
scrapy crawl app -a max_apps=10
```

### Google Play Store

```bash
scrapy crawl play122
```

With a custom app limit:

```bash
scrapy crawl play122 -a max_apps=10
```

---

## Output

### Apple App Store

| File | Description |
|---|---|
| `scraped_apps.json` | All scraped records in JSON format |
| `scraped_apps1.xlsx` | Excel workbook, updated after each item |
| `exist.txt` | Processed Apple App Store URLs (deduplication cache) |

### Google Play Store

| File | Description |
|---|---|
| `appstore_combined_apps1.jsonl` | JSON Lines output (live feed) |
| `playstore_apps_<timestamp>.csv` | CSV export on spider close |
| `playstore_apps_<timestamp>.xlsx` | Styled Excel export on spider close |
| `exist1.txt` | Processed Play Store URLs (deduplication cache) |

---

## Extracted Fields

### Apple App Store

`app_name`, `sub_title`, `published_by`, `reviews`, `ratings`, `size`, `categories`, `age_rating`, `languages`, `price`, `in_app_purchases`, `capabilities`, `platforms`, `description`, `website`, `app_support`, `privacy_policy`, `logo_image_stored`, `updated_date`

### Google Play Store

`app_name`, `published_by`, `reviews`, `rating_for`, `downloads`, `price`, `category`, `platforms`, `compatibility`, `description`, `short_description`, `in_app_purchases`, `privacy_policy`, `updated_date`, `images_path`, `website`, `email`, `address`

---

## Project Structure

```
app-store-scraper/
├── macprice.py          # Apple App Store spider (Selenium + Scrapy)
├── playprice.py         # Google Play Store spider (Scrapy)
├── requirements.txt     # Python dependencies
├── runner.bat           # Windows runner for Apple spider
├── runner1.bat          # Windows runner for Play spider
├── _env                 # .env template
├── exist.txt            # Apple URL dedup cache
├── exist1.txt           # Play URL dedup cache
├── scraped_apps.json    # Apple output (JSON)
└── scraped_apps1.xlsx   # Apple output (Excel)
```

---

## Notes

- Session cookies in `macprice.py` may expire — update them from your browser if requests fail
- ChromeDriver must match your installed Chrome version (Apple spider only)
- The `max_apps` limit is a hard cap — the spider closes immediately once reached, without queuing further suggestions
- Keep `.env` credentials private — never commit them to version control

---

## License

For educational and personal use only. Respect Apple and Google's terms of service and `robots.txt`.