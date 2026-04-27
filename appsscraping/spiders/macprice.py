import scrapy
import json
import time
import os
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
import requests
import re
from dotenv import load_dotenv
import ftfy

def fix_encoding(text):
    if not text:
        return text
    return ftfy.fix_text(text)

LABELS = {
    'en': {
        'size': 'Size',
        'category': 'Category',
        'compatibility': 'Compatibility',
        'age_rating': 'Age Rating',
        'ages': 'Ages',
        'languages': 'Languages',
        'price': 'Price',
        'developer_website': 'Developer Website',
        'app_support': 'App Support',
        'privacy_policy': 'Privacy Policy',
        'in_app_purchases': 'App Purchases',
        'published_by': 'Developer',
        'developer': 'Developer',
        'rating': 'Ratings',
        'ratings_text': 'Ratings',
    },
    'de': {
        'size': 'Größe',
        'category': 'Kategorie',
        'compatibility': 'Kompatibilit',
        'age_rating': 'Alter',
        'ages': 'Alter',
        'languages': 'Sprachen',
        'price': 'Preis',
        'developer_website': 'Website des Entwicklers',
        'app_support': 'App-Support',
        'privacy_policy': 'Datenschutzrichtlinie',
        'in_app_purchases': 'App',
        'published_by': 'Entwicklungsteam',
        'developer': 'Entwicklungsteam',
        'rating': 'Bewertungen',
        'ratings_text': 'Bewertungen',
    }
}

def strip_currency(price_str):
    """Remove currency symbols and clean price string, returning only the numeric value."""
    if not price_str:
        return price_str
    cleaned = re.sub(r'[\$€\s]', '', price_str)
    cleaned = cleaned.replace(',', '.')
    return cleaned.strip()


class AppleAppStoreAPISpider(scrapy.Spider):
    name = "app"
    custom_settings = {
        'DOWNLOAD_DELAY': 0.5,
        'CONCURRENT_REQUESTS': 1,
        'RETRY_TIMES': 5,
        'RETRY_HTTP_CODES': [500, 502, 503, 504, 408, 429, 404],
        'DOWNLOAD_TIMEOUT': 60,
    }
    start_urls =   [
        # 'https://apps.apple.com/us/app/hotschedules/id294934058',
        # 'https://apps.apple.com/us/app/shadowrocket/id932747118',
        # 'https://apps.apple.com/us/app/procreate-pocket/id916366645',
        # 'https://apps.apple.com/us/app/ankimobile-flashcards/id373493387',
        # 'https://apps.apple.com/us/app/skyview/id404990064',
        # 'https://apps.apple.com/us/app/tonalenergy-tuner-metronome/id497716362',
        # 'https://apps.apple.com/us/app/radarscope/id288419283',
        # 'https://apps.apple.com/us/app/walkout-song-dj/id741990930',
        # 'https://apps.apple.com/us/app/paprika-recipe-manager-3/id1303222868',
        # 'https://apps.apple.com/us/app/monash-fodmap-diet/id586149216',
        # 'https://apps.apple.com/us/app/fl-studio-mobile/id432850619',
        # 'https://apps.apple.com/us/app/milgps/id405835358',
        # 'https://apps.apple.com/us/app/autosleep-watch-sleep-tracker/id1164801111',
        # 'https://apps.apple.com/us/app/imo-video-calls-and-chat-hd/id1400579543',
        # 'https://apps.apple.com/us/app/streaks/id963034692',
        # 'https://apps.apple.com/us/app/radaromega-doppler-radar-app/id1439881811',
        # 'https://apps.apple.com/us/app/quickbend-conduit-bending/id1010311475',
        # 'https://apps.apple.com/us/app/threema-the-secure-messenger/id578665578',
        # 'https://apps.apple.com/us/app/autosnore-snoring-recorder/id6746705608',
        # 'https://apps.apple.com/us/app/liveatc-air-radio/id317809458',
        # 'https://apps.apple.com/us/app/goblin-tools/id6449003064',
        # 'https://apps.apple.com/us/app/pdg-promote-2026/id482303584',
        'https://apps.apple.com/us/app/spirit-talker/id1536762482',
        'https://apps.apple.com/us/app/dont-miss-a-beat-cath-lab/id6759580185',
        'https://apps.apple.com/us/app/skysafari-8-plus/id6752672698'
]

    def __init__(self, max_apps=None, *args, **kwargs):
        super(AppleAppStoreAPISpider, self).__init__(*args, **kwargs)
        import warnings
        warnings.filterwarnings('ignore')
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        import logging
        logging.getLogger('selenium').setLevel(logging.ERROR)
        logging.getLogger('urllib3').setLevel(logging.ERROR)
        self.driver = None
        self.session = requests.Session()
        self.session.verify = False
        self.processed_urls = set()
        self.existing_urls = set()
        self.scraped_count = 0
        self.visited_for_suggestions = set()
        self.max_apps = int(max_apps) if max_apps else 3

        # ── flag: once True, nothing new is yielded and spider closes ──
        self._limit_reached = False

        # Start URLs tracking
        self._start_urls_remaining = set(
            self.normalize_app_store_url(u) for u in self.start_urls
        )
        self._start_urls_done = False
        self._pending_suggestions = []

        load_dotenv()
        self.username = os.getenv('PLAYSTORE_USERNAME')
        self.password = os.getenv('PLAYSTORE_PASSWORD')
        if not self.username or not self.password:
            raise ValueError("PLAYSTORE_USERNAME and PLAYSTORE_PASSWORD must be set in .env file")
        self.image_api_url = f"https://{self.username}:{self.password}Your APi Url Here/api/store-image"
        self.insert_api_url = f"https://{self.username}:{self.password}Your APi Url Here/api/insert-appstore-app"
        self.get_urls_api = f"https://{self.username}:{self.password}Your APi Url Here/api/get-appstore-apps-urls"
        self.logger.info(f"=" * 60)
        self.logger.info(f"🎯 TARGET: Scrape {self.max_apps} unique apps")
        self.logger.info(f"Using USERNAME: {self.username}")
        self.logger.info(f"=" * 60)
        self._mac_urls_cache = {}
        self._platforms_cache = {}
        self._license_cache = {}
        self._scraped_records = []
        self.load_existing_urls()

    def _stop_if_limit(self):
        """Call this whenever the limit is freshly hit to close the spider."""
        if not self._limit_reached:
            self._limit_reached = True
            self.logger.info(f"🛑 LIMIT {self.max_apps} REACHED — closing spider now.")
            self.crawler.engine.close_spider(self, 'limit_reached')

    def load_existing_urls(self):
        try:
            print(f"\n📥 Fetching existing URLs from database...")
            response = requests.get(self.get_urls_api, timeout=30, verify=False)
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, dict) and 'urls' in data:
                    urls = data['urls']
                elif isinstance(data, list):
                    urls = data
                else:
                    urls = []
                for url in urls:
                    if isinstance(url, dict) and 'url' in url:
                        url = url['url']
                    normalized_url = self.normalize_app_store_url(url) if url else ''
                    if normalized_url:
                        self.existing_urls.add(normalized_url)
                with open('exist1.txt', 'w', encoding='utf-8') as f:
                    for url in sorted(self.existing_urls):
                        f.write(f"{url}\n")
                print(f"✓ Loaded {len(self.existing_urls)} existing URLs from database")
            else:
                print(f"⚠️  Failed to fetch URLs from API: Status {response.status_code}")
                self.load_from_exist_file()
        except requests.exceptions.RequestException as e:
            print(f"⚠️  Error fetching URLs from API: {e}")
            self.load_from_exist_file()
        except Exception as e:
            print(f"⚠️  Unexpected error loading existing URLs: {e}")
            self.load_from_exist_file()

    def load_from_exist_file(self):
        if os.path.exists('exist1.txt'):
            try:
                with open('exist1.txt', 'r', encoding='utf-8') as f:
                    for line in f:
                        url = line.strip()
                        if url:
                            self.existing_urls.add(url)
                print(f"✓ Loaded {len(self.existing_urls)} URLs from exist1.txt file")
            except Exception as e:
                print(f"⚠️  Error reading exist1.txt: {e}")

    def save_url_to_exist_file(self, url):
        try:
            with open('exist1.txt', 'a', encoding='utf-8') as f:
                f.write(f"{url}\n")
        except Exception as e:
            self.logger.warning(f"Failed to append URL to exist1.txt: {e}")

    def normalize_app_store_url(self, url):
        if not url:
            return ''
        url = url.replace('/de/', '/us/')
        url = url.split('?')[0]
        return url

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super(AppleAppStoreAPISpider, cls).from_crawler(crawler, *args, **kwargs)
        return spider

    def store_image_via_api(self, image_url, retries=3):
        if not image_url:
            return ""
        for attempt in range(1, retries + 1):
            try:
                self.logger.info(f"📸 Uploading image (attempt {attempt}): {image_url[:100]}...")
                response = requests.post(
                    self.image_api_url,
                    data={"url": image_url},
                    timeout=30,
                    verify=False
                )
                if response.status_code == 200:
                    try:
                        result = response.json()
                        if result.get("status") == "success":
                            stored_url = result.get("url", "")
                            self.logger.info(f"✓ Image stored: {stored_url}")
                            return stored_url
                        else:
                            self.logger.warning(f"Image upload failed: {result}")
                    except ValueError:
                        self.logger.warning(f"Invalid JSON response from image API")
                else:
                    self.logger.warning(f"Image API returned {response.status_code} (attempt {attempt})")
            except Exception as e:
                self.logger.error(f"Error uploading image (attempt {attempt}): {e}")
            if attempt < retries:
                time.sleep(2)
        return ""

    def extract_app_urls_from_page(self, html_content):
        if not html_content:
            return []
        urls = []
        try:
            selector = scrapy.Selector(text=html_content)
            app_links = selector.css('div[class="small-lockup-item svelte-3i89sk"] a::attr(href)').getall()
            if not app_links:
                app_links = selector.css('a[href*="/app/"][href*="/id"]::attr(href)').getall()
            seen = set()
            for link in app_links:
                if '/app/' in link and '/id' in link:
                    if link.startswith('/'):
                        full_url = f"https://apps.apple.com{link}"
                    else:
                        full_url = link
                    normalized_url = self.normalize_app_store_url(full_url)
                    if normalized_url and normalized_url not in seen:
                        seen.add(normalized_url)
                        urls.append(normalized_url)
            self.logger.info(f"🔗 Found {len(urls)} suggestion URLs from page")
        except Exception as e:
            self.logger.error(f"Error extracting app URLs: {e}")
        return urls

    def _mark_start_url_done(self, normalized_url):
        self._start_urls_remaining.discard(normalized_url)
        if not self._start_urls_remaining and not self._start_urls_done:
            self._start_urls_done = True
            self.logger.info(
                f"✅ All start URLs finished — flushing {len(self._pending_suggestions)} queued suggestions"
            )

    def _queue_suggestions(self, urls):
        # ── Hard gate: never queue anything after limit is reached ──
        if self._limit_reached:
            return

        for url in urls:
            if self._limit_reached:
                return

            normalized_url = self.normalize_app_store_url(url)
            if not normalized_url:
                continue
            if normalized_url in self.visited_for_suggestions:
                continue
            self.visited_for_suggestions.add(normalized_url)

            is_new = (normalized_url not in self.existing_urls and
                      normalized_url not in self.processed_urls)
            self.logger.info(f"🔄 Queueing ({'NEW' if is_new else 'known'}): {normalized_url}")

            req = scrapy.Request(
                normalized_url,
                callback=self.parse,
                dont_filter=True,
                errback=self.handle_error
            )

            if not self._start_urls_done:
                self._pending_suggestions.append(req)
            else:
                yield req

        if self._start_urls_done and self._pending_suggestions and not self._limit_reached:
            while self._pending_suggestions:
                if self._limit_reached:
                    break
                yield self._pending_suggestions.pop(0)

    def init_driver(self):
        if self.driver:
            return
        options = webdriver.ChromeOptions()
        options.add_argument("--headless")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--ignore-certificate-errors")
        options.add_argument("--ignore-ssl-errors")
        options.add_argument("--allow-insecure-localhost")
        options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )

    def check_url_availability(self, url):
        try:
            response = self.session.get(url, timeout=15, allow_redirects=True)
            return response.status_code == 200
        except Exception as e:
            self.logger.warning(f"URL check failed for {url}: {e}")
            return False

    def get_selenium_html(self, url):
        self.init_driver()
        try:
            self.driver.get(url)
            time.sleep(6)
            try:
                expanded_btn = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 'button.expanded-media-header'))
                )
                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", expanded_btn)
                time.sleep(1)
                try:
                    expanded_btn.click()
                except Exception:
                    self.driver.execute_script("arguments[0].click();", expanded_btn)
                self.logger.info("✅ Clicked expanded-media-header button")
                time.sleep(3)
            except Exception:
                pass
            self.driver.execute_script("window.scrollTo(0, 500);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, 1000);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, 2000);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, 3000);")
            time.sleep(2)
            self.driver.execute_script("""
                var shelf = document.getElementById('product_media_mac_');
                if (shelf) {
                    shelf.scrollIntoView();
                    var list = shelf.querySelector('.shelf-grid__list');
                    if (list) list.scrollLeft = 9999;
                }
            """)
            time.sleep(3)
            html = self.driver.page_source
            mac_urls = []
            seen_keys = set()
            try:
                mac_sel = scrapy.Selector(text=html)
                for picture in mac_sel.css('#product_media_mac_ picture'):
                    sources = picture.css('source[type="image/webp"]')
                    if not sources:
                        sources = picture.css('source[type="image/jpeg"]')
                    if not sources:
                        sources = picture.css('source')
                    best_url, best_width = '', 0
                    for source in sources:
                        srcset = source.attrib.get('srcset', '')
                        if not srcset:
                            continue
                        for entry in srcset.split(','):
                            parts = entry.strip().split(' ')
                            url_candidate = parts[0]
                            try:
                                width = int(parts[1].replace('w', '')) if len(parts) > 1 else 0
                            except Exception:
                                width = 0
                            if width > best_width:
                                best_width, best_url = width, url_candidate
                    if not best_url or 'Placeholder' in best_url:
                        continue
                    key = re.sub(r'/\d+x\d+[^/]*$', '', best_url).split('/')[-1]
                    if key and key not in seen_keys:
                        seen_keys.add(key)
                        mac_urls.append(best_url)
                        self.logger.info(f"💻 Mac URL found: {best_url}")
                self.logger.info(f"🔍 Mac sources found in page_source: {len(mac_urls)}")
                if not mac_urls:
                    mac_shelf_html = mac_sel.css('#product_media_mac_').get('')
                    self.logger.info(f"🔍 Mac shelf HTML length: {len(mac_shelf_html)}")
                    if not mac_shelf_html:
                        self.logger.warning(f"⚠️ #product_media_mac_ not found in page at all")
            except Exception as e:
                self.logger.warning(f"⚠️ Mac extraction error: {e}")
            self._mac_urls_cache[url] = mac_urls
            try:
                platforms_text = ''
                jld_match = re.search(r'"availableOnDevice"\s*:\s*"([^"]+)"', html)
                if jld_match:
                    platforms_text = jld_match.group(1).strip()
                    self.logger.info(f"📱 Platforms from JSON-LD availableOnDevice: '{platforms_text}'")
                if not platforms_text:
                    match = re.search(r'class="all-platforms-names[^"]*">([^<]+)<', html)
                    platforms_text = match.group(1).strip() if match else ''
                    if platforms_text:
                        self.logger.info(f"📱 Platforms from all-platforms-names div: '{platforms_text}'")
                self._platforms_cache[url] = platforms_text
                self.logger.info(f"📱 Platforms found: '{platforms_text}'")
            except Exception as e:
                self._platforms_cache[url] = ''
                self.logger.warning(f"⚠️ Platforms not found for {url}: {e}")
            license_text = ''
            try:
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                license_btn = None
                for link_text in ["License Agreement", "Lizenzvertrag"]:
                    try:
                        license_btn = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable((By.XPATH, f'//a[normalize-space(text())="{link_text}"]'))
                        )
                        break
                    except Exception:
                        continue
                if license_btn:
                    self.driver.execute_script("arguments[0].scrollIntoView();", license_btn)
                    time.sleep(1)
                    license_btn.click()
                    time.sleep(2)
                    modal = WebDriverWait(self.driver, 10).until(
                        EC.visibility_of_element_located((By.CSS_SELECTOR, 'dialog[data-testid="dialog"][aria-hidden="false"] .content-modal-container'))
                    )
                    license_text = modal.text.strip()
                    close_btn = self.driver.find_element(By.CSS_SELECTOR, 'button[data-testid="content-modal-close-button"]')
                    close_btn.click()
                    time.sleep(1)
                    self.logger.info(f"📜 License text extracted: {len(license_text)} chars")
                else:
                    self.logger.warning(f"⚠️ License link not found for {url}")
            except Exception as e:
                self.logger.warning(f"⚠️ License extraction failed: {e}")
            self._license_cache[url] = license_text
            return html
        except Exception as e:
            self.logger.error(f"Selenium fetch error for {url}: {e}")
            return None

    def extract_screenshots_from_html(self, html, selenium_driver=None):
        if not html:
            return {'iphone': [], 'mac': []}
        screenshots = {'iphone': [], 'mac': []}
        selector = scrapy.Selector(text=html)
        video_posters = selector.css('#product_media_phone_ video::attr(poster)').getall()
        for poster in video_posters:
            if poster and 'Placeholder' not in poster:
                poster = re.sub(r'/\d+x\d+\w+\.webp$', '/1286x594bb.webp', poster)
                screenshots['iphone'].append(poster)
        sources = selector.css('#product_media_phone_ picture source[type="image/webp"]')
        self.logger.info(f"🔍 Total webp sources found: {len(sources)}")
        for source in sources:
            srcset = source.attrib.get('srcset', '')
            if not srcset:
                continue
            best_url, best_width = '', 0
            for entry in srcset.split(','):
                parts = entry.strip().split(' ')
                url = parts[0]
                try:
                    width = int(parts[1].replace('w', '')) if len(parts) > 1 else 0
                except Exception:
                    width = 0
                if width > best_width:
                    best_width, best_url = width, url
            if best_url and 'Placeholder' not in best_url and best_url not in screenshots['iphone']:
                screenshots['iphone'].append(best_url)
                self.logger.info(f"📱 iPhone URL: {best_url}")
        self.logger.info(f"📊 Extracted: iPhone={len(screenshots['iphone'])}, Mac={len(screenshots['mac'])}")
        return screenshots

    def extract_iphone_images_from_api(self, data):
        screenshots = data.get('screenshotUrls', []) or []
        self.logger.info(f"📱 iPhone screenshots from iTunes API: {len(screenshots)} found")
        for idx, url in enumerate(screenshots, 1):
            self.logger.info(f"  #{idx}: {url}")
        return screenshots

    def extract_mac_images_from_api(self, data, limit=None):
        ipad_count = len(data.get('ipadScreenshotUrls', []) or [])
        self.logger.info(f"💻 Mac from iTunes API: skipping {ipad_count} iPad URLs")
        return []

    def _needs_de_update(self, app_id):
        try:
            detail_url = f"https://{self.username}:{self.password}Your APi Url Here/api/get-app-detail?app_id={app_id}"
            response = requests.get(detail_url, timeout=10, verify=False)
            if response.status_code == 200:
                data = response.json()
                de_desc = data.get('iphone_description_de', '')
                if not de_desc or de_desc.strip() == '':
                    self.logger.info(f"🔍 App {app_id} has empty DE description — needs update")
                    return True
        except Exception as e:
            self.logger.warning(f"⚠️ Could not check DE status for {app_id}: {e}")
        return False

    def parse(self, response):
        # ── Hard gate at entry: drop response if limit already hit ──
        if self._limit_reached:
            return

        app_id = response.url.split('/id')[-1].split('?')[0]
        normalized_url = self.normalize_app_store_url(response.url)
        us_url = response.url.replace('/de/', '/us/') if '/de/' in response.url else response.url
        de_url = us_url.replace('/us/', '/de/')

        if normalized_url in self.existing_urls:
            suggestion_urls = self.extract_app_urls_from_page(response.text)
            needs_de_rescrape = self._needs_de_update(app_id)
            if needs_de_rescrape:
                self.logger.info(f"🔄 KNOWN but missing DE data — re-scraping: {app_id}")
                self.existing_urls.discard(normalized_url)
            else:
                self.logger.info(f"⏭️  KNOWN – skipping scrape, mining {len(suggestion_urls)} suggestions: {app_id}")
                self._mark_start_url_done(normalized_url)
                yield from self._queue_suggestions(suggestion_urls)
                return

        if normalized_url in self.processed_urls:
            self.logger.info(f"⏭️  Skipping duplicate: {app_id}")
            return

        us_html = self.get_selenium_html(us_url)
        us_mac_urls = self._mac_urls_cache.pop(us_url, [])
        us_platforms = self._platforms_cache.pop(us_url, '')
        us_license = self._license_cache.pop(us_url, '')
        de_html = self.get_selenium_html(de_url) if self.check_url_availability(de_url) else None
        de_mac_urls = self._mac_urls_cache.pop(de_url, [])
        de_platforms = self._platforms_cache.pop(de_url, '') or us_platforms
        de_license = self._license_cache.pop(de_url, '') or us_license

        if not us_html:
            self.logger.error(f"Failed to fetch US page for app {app_id}")
            return

        suggestion_urls = self.extract_app_urls_from_page(us_html)
        self.processed_urls.add(normalized_url)

        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        self.logger.info(f"📱 App {self.scraped_count + 1}/{self.max_apps}: {app_id}")
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        us_screenshots_html = self.extract_screenshots_from_html(us_html)
        us_screenshots_html['mac'] = us_mac_urls
        if de_html:
            de_screenshots_html = self.extract_screenshots_from_html(de_html)
            de_screenshots_html['mac'] = de_mac_urls
        else:
            de_screenshots_html = {'iphone': [], 'mac': []}

        meta = {
            'app_id': app_id,
            'us_url': us_url,
            'de_url': de_url,
            'us_html': us_html,
            'de_html': de_html,
            'de_available': de_html is not None,
            'us_screenshots_html': us_screenshots_html,
            'de_screenshots_html': de_screenshots_html,
            'suggestion_urls': suggestion_urls,
            'normalized_url': normalized_url,
            'license_us': us_license,
            'license_de': de_license,
            'platforms_us': us_platforms,
            'platforms_de': de_platforms,
        }
        yield scrapy.Request(
            f"https://itunes.apple.com/lookup?id={app_id}",
            callback=self.parse_lookup_us,
            meta=meta,
            dont_filter=True,
            errback=self.handle_error
        )

    def handle_error(self, failure):
        self.logger.error(f"Request failed: {failure.request.url}")
        self.logger.error(f"Error: {failure.value}")
        meta = failure.request.meta
        if 'app_id' in meta:
            yield from self.finalize(meta)

    def parse_lookup_us(self, response):
        # ── Hard gate ──
        if self._limit_reached:
            return

        meta = response.meta
        self.logger.info(f"━━━ PARSING US LOOKUP ━━━")
        if response.status != 200:
            self.logger.error(f"iTunes lookup failed for app {meta['app_id']}: {response.status}")
            meta['iphone_description_us'] = ''
            meta['iphone_images_us'] = []
            meta['mac_images_us'] = []
        else:
            try:
                data = json.loads(response.text).get('results', [])
                if data:
                    data = data[0]
                    meta['iphone_description_us'] = data.get('description', '')
                    meta['created_at'] = data.get('releaseDate', '')
                    meta['updated_at'] = data.get('currentVersionReleaseDate', '')

                    iphone_api = self.extract_iphone_images_from_api(data)
                    all_iphone = []
                    seen = set()

                    def get_image_key(url):
                        clean = re.sub(r'/\d+x\d+bb\.\w+$', '', url)
                        return clean.split('/')[-1]

                    for url in iphone_api:
                        key = get_image_key(url)
                        if key not in seen:
                            all_iphone.append(url)
                            seen.add(key)
                    for url in meta.get('us_screenshots_html', {}).get('iphone', []):
                        key = get_image_key(url)
                        if key not in seen:
                            all_iphone.append(url)
                            seen.add(key)

                    uploaded_iphone = []
                    for img_url in all_iphone:
                        stored = self.store_image_via_api(img_url)
                        if stored:
                            uploaded_iphone.append(stored)
                    meta['iphone_images_us'] = uploaded_iphone

                    mac_api = self.extract_mac_images_from_api(data)
                    all_mac = []
                    seen_mac = set()
                    for url in mac_api:
                        key = get_image_key(url)
                        if key not in seen_mac:
                            all_mac.append(url)
                            seen_mac.add(key)
                    for url in meta.get('us_screenshots_html', {}).get('mac', []):
                        key = get_image_key(url)
                        if key not in seen_mac:
                            all_mac.append(url)
                            seen_mac.add(key)

                    uploaded_mac = []
                    for img_url in all_mac:
                        stored = self.store_image_via_api(img_url)
                        if stored:
                            uploaded_mac.append(stored)
                    meta['mac_images_us'] = uploaded_mac
            except Exception as e:
                self.logger.warning(f"Failed to parse US lookup for {meta['app_id']}: {e}")
                import traceback
                self.logger.error(traceback.format_exc())
                meta['iphone_description_us'] = ''
                meta['iphone_images_us'] = []
                meta['mac_images_us'] = []
                meta.setdefault('created_at', '')
                meta.setdefault('updated_at', '')

        if meta.get('de_available'):
            yield scrapy.Request(
                f"https://itunes.apple.com/de/lookup?id={meta['app_id']}",
                callback=self.parse_lookup_de,
                meta=meta,
                dont_filter=True,
                errback=self.handle_error
            )
        else:
            meta['iphone_description_de'] = ''
            meta['iphone_images_de'] = []
            meta['mac_images_de'] = []
            yield from self.finalize(meta)

    def translate_to_german(self, text):
        if not text:
            return ''
        try:
            from deep_translator import GoogleTranslator
            chunks = [text[i:i+4500] for i in range(0, len(text), 4500)]
            translated_chunks = []
            for chunk in chunks:
                translated = GoogleTranslator(source='en', target='de').translate(chunk)
                translated_chunks.append(translated or chunk)
            return ''.join(translated_chunks)
        except Exception as e:
            self.logger.warning(f"⚠️ Translation failed: {e}")
            return text

    def parse_lookup_de(self, response):
        # ── Hard gate ──
        if self._limit_reached:
            return

        meta = response.meta
        self.logger.info(f"━━━ PARSING DE LOOKUP ━━━")
        if response.status != 200:
            self.logger.warning(f"DE iTunes lookup failed for app {meta['app_id']}: {response.status}")
            meta['iphone_description_de'] = ''
            meta['iphone_images_de'] = []
            meta['mac_images_de'] = []
        else:
            try:
                data = json.loads(response.text).get('results', [])
                if data:
                    data = data[0]
                    desc_de = data.get('description', '')
                    en_desc = meta.get('iphone_description_us', '')
                    if not desc_de.strip() or desc_de.strip() == en_desc.strip():
                        self.logger.info(f"ℹ️  DE description missing/identical — translating EN to German...")
                        desc_de = self.translate_to_german(en_desc)
                    meta['iphone_description_de'] = desc_de

                    iphone_api = self.extract_iphone_images_from_api(data)
                    all_iphone = []
                    seen = set()

                    def get_image_key(url):
                        clean = re.sub(r'/\d+x\d+bb\.\w+$', '', url)
                        return clean.split('/')[-1]

                    for url in iphone_api:
                        key = get_image_key(url)
                        if key not in seen:
                            all_iphone.append(url)
                            seen.add(key)
                    for url in meta.get('de_screenshots_html', {}).get('iphone', []):
                        key = get_image_key(url)
                        if key not in seen:
                            all_iphone.append(url)
                            seen.add(key)

                    uploaded_iphone = []
                    for img_url in all_iphone:
                        stored = self.store_image_via_api(img_url)
                        if stored:
                            uploaded_iphone.append(stored)
                    meta['iphone_images_de'] = uploaded_iphone

                    mac_api = self.extract_mac_images_from_api(data)
                    all_mac = []
                    seen_mac = set()
                    for url in mac_api:
                        key = get_image_key(url)
                        if key not in seen_mac:
                            all_mac.append(url)
                            seen_mac.add(key)
                    for url in meta.get('de_screenshots_html', {}).get('mac', []):
                        key = get_image_key(url)
                        if key not in seen_mac:
                            all_mac.append(url)
                            seen_mac.add(key)

                    uploaded_mac = []
                    for img_url in all_mac:
                        stored = self.store_image_via_api(img_url)
                        if stored:
                            uploaded_mac.append(stored)
                    meta['mac_images_de'] = uploaded_mac
            except Exception as e:
                self.logger.warning(f"Failed to parse DE lookup for {meta['app_id']}: {e}")
                import traceback
                self.logger.error(traceback.format_exc())
                meta['iphone_description_de'] = ''
                meta['iphone_images_de'] = []
                meta['mac_images_de'] = []

        yield from self.finalize(meta)

    def finalize(self, meta):
        # ── Hard gate ──
        if self._limit_reached:
            return

        try:
            self.logger.info(f"━━━ FINALIZING APP {meta['app_id']} ━━━")
            en = self.extract_page_data(
                scrapy.Selector(text=meta.get('us_html', '')), 'en'
            ) if meta.get('us_html') else {}
            de = self.extract_page_data(
                scrapy.Selector(text=meta.get('de_html', '')), 'de'
            ) if meta.get('de_html') else {}

            in_app_en = '1' if en.get('in_app_purchases', False) else '0'
            in_app_de = '1' if de.get('in_app_purchases', False) else '0'

            # Skip Free / no-price / coming-soon apps
            raw_price_en = en.get('price', '').strip()
            skip_values = {'free', 'kostenlos', 'coming soon', 'demnächst', ''}
            if raw_price_en.lower() in skip_values:
                self.logger.info(
                    f"⏭️  Skipping — price is '{raw_price_en}' (Free/no-price/coming soon): {meta['app_id']}"
                )
                self._mark_start_url_done(meta.get('normalized_url', ''))
                yield from self._queue_suggestions(meta.get('suggestion_urls', []))
                return

            # Validation: skip if name or category is empty
            app_name = en.get('app_name', '').strip()
            category = en.get('categories', '').strip()
            if not app_name or not category:
                self.logger.warning(f"⏭️  Skipping — missing name or category: name='{app_name}' category='{category}'")
                self._mark_start_url_done(meta.get('normalized_url', ''))
                yield from self._queue_suggestions(meta.get('suggestion_urls', []))
                return

            # Validation: skip if app name is not English only
            if not re.match(r'^[A-Za-z0-9\s\-_\.\,\!\?\&\'\"\(\)\[\]\:\;\/\+\#\@\%\*]+$', app_name):
                self.logger.warning(f"⏭️  Skipping — non-English name: '{app_name}'")
                self._mark_start_url_done(meta.get('normalized_url', ''))
                yield from self._queue_suggestions(meta.get('suggestion_urls', []))
                return

            api_data = {
                'logoImagePath': en.get('logo_image_stored', ''),
                'appName': fix_encoding(app_name),
                'subTitleEn': fix_encoding(en.get('sub_title', '')),
                'subTitleDe': fix_encoding(de.get('sub_title', '') or en.get('sub_title', '')),
                'iphoneDescriptionEn': fix_encoding(meta.get('iphone_description_us', '')),
                'iphoneDescriptionDe': fix_encoding(meta.get('iphone_description_de') or self.translate_to_german(meta.get('iphone_description_us', ''))),
                'macDescriptionEn': fix_encoding(meta.get('iphone_description_us', '')),
                'macDescriptionDe': fix_encoding(meta.get('iphone_description_de') or self.translate_to_german(meta.get('iphone_description_us', ''))),
                'privacyPolicy': en.get('privacy_policy', ''),
                'licenseAgreementEn': meta.get('license_us', ''),
                'licenseAgreementDe': meta.get('license_de', ''),
                'appSupport': en.get('app_support', ''),
                'updatedDate': en.get('updated_date', ''),
                'publishedBy': en.get('published_by', ''),
                'reviews': en.get('reviews', '0'),
                'ratings': en.get('ratings', '0'),
                'downloads': en.get('downloads', '0'),
                'categoryEn': category,
                'categoryDe': de.get('categories', '') or category,
                'size': en.get('size', ''),
                'capabilitiesEn': en.get('capabilities', ''),
                'capabilitiesDe': fix_encoding(de.get('capabilities', '') or en.get('capabilities', '')),
                'platformsEn': meta.get('platforms_us', ''),
                'platformsDe': meta.get('platforms_de', ''),
                'languagesEn': en.get('languages', ''),
                'languagesDe': de.get('languages', ''),
                'ageRating': en.get('age_rating', ''),
                'priceEn': strip_currency(en.get('price', 'Free')),
                'priceDe': strip_currency(de.get('price', 'Free')),
                'inAppPurchasesEn': in_app_en,
                'inAppPurchasesDe': in_app_de,
                'website': en.get('website', ''),
                'created_at': meta.get('created_at', ''),
                'updated_at': meta.get('updated_at', ''),
                'iphoneImagePathEn': ",".join(filter(None, meta.get('iphone_images_us', []))),
                'iphoneImagePathDe': ",".join(filter(None, meta.get('iphone_images_de') or meta.get('iphone_images_us', []))),
                'macImagesPathEn': ",".join(filter(None, meta.get('mac_images_us', []))),
                'macImagesPathDe': ",".join(filter(None, meta.get('mac_images_de', []))),
                'url': meta.get('us_url', '')
            }

            # ── Count and enforce limit ──────────────────────────────────────
            self.scraped_count += 1
            self.logger.info(f"✅ App {self.scraped_count}/{self.max_apps} saved: {api_data['appName']}")

            # DB upload commented out
            api_success = self.save_via_api(api_data)
            if api_success:
                normalized_url = meta.get('normalized_url')
                if normalized_url:
                    self.existing_urls.add(normalized_url)
                    self.save_url_to_exist_file(normalized_url)

            yield api_data
            self._scraped_records.append(api_data)
            self._save_outputs()

            # ── Stop immediately when limit is hit — do NOT queue more ───────
            if self.scraped_count >= self.max_apps:
                self._stop_if_limit()
                return   # don't queue suggestions

            # Mark start URL done and queue suggestions only if under limit
            self._mark_start_url_done(meta.get('normalized_url', ''))
            yield from self._queue_suggestions(meta.get('suggestion_urls', []))

        except Exception as e:
            self.logger.error(f"Error in finalize for app {meta.get('app_id')}: {e}")
            import traceback
            self.logger.error(traceback.format_exc())

    def _save_outputs(self):
        try:
            with open('scraped_apps.json', 'w', encoding='utf-8') as f:
                json.dump(self._scraped_records, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.logger.warning(f"⚠️ JSON save failed: {e}")
        try:
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Apps"
            if self._scraped_records:
                headers = list(self._scraped_records[0].keys())
                ws.append(headers)
                for record in self._scraped_records:
                    ws.append([str(record.get(h, '')) for h in headers])
            wb.save('scraped_apps1.xlsx')
        except ImportError:
            self.logger.warning("⚠️ openpyxl not installed: pip install openpyxl")
        except Exception as e:
            self.logger.warning(f"⚠️ Excel save failed: {e}")

    def extract_page_data(self, selector, locale):
        data = {}
        labels = LABELS[locale]
        try:
            logo_srcsets = selector.xpath('//picture/source/@srcset').getall()
            logo = ''
            for srcset in logo_srcsets:
                candidate = srcset.split(' ')[0]
                if candidate and 'Placeholder.mill' not in candidate and '/Features' not in candidate:
                    logo = candidate
                    break
            if logo:
                logo_url = logo.split(' ')[0]
                self.logger.info(f"🏷️  Logo URL ({locale}): {logo_url}")
                stored = self.store_image_via_api(logo_url)
                data['logo_image_stored'] = stored if stored else ''
            else:
                data['logo_image_stored'] = ''

            data['app_name'] = fix_encoding(selector.xpath("//h1[@class='svelte-1bm25t']/text()").get('').strip())
            data['sub_title'] = fix_encoding(selector.xpath('//h2[contains(@class,"subtitle")]/text()').get('').strip())
            data['published_by'] = selector.css('p.svelte-1lzdwrg b::text').get('').strip()
            reviews_text = selector.xpath('//div[@class="badge-dt svelte-bpc9sn"]//span[contains(text(),"Ratings") or contains(text(),"Bewertungen")]/text()').get('').strip()
            reviews = reviews_text.replace(" Ratings", "").replace(" Bewertungen", "").replace("K", "000").replace("M", "000000").replace(".", "").strip()
            data['reviews'] = reviews if reviews else '0'
            data['ratings'] = selector.xpath('//div[@class="badge-dd svelte-bpc9sn"]//span[@class="text-container svelte-bpc9sn"][@aria-hidden="true"]/text()').get('').strip() or '0'
            data['downloads'] = selector.css(".information-list__item__definition.l-column.small-9.medium-6::text").get('').strip()
            size_value = selector.xpath('//div[@class="badge-dt svelte-bpc9sn"][.//span[contains(text(),"Size") or contains(text(),"Größe")]]/following-sibling::div[@class="badge-dd svelte-bpc9sn"]//span[@class="text-container svelte-bpc9sn"]/text()').get('').strip()
            size_unit = selector.xpath('//div[@class="badge-dt svelte-bpc9sn"][.//span[contains(text(),"Size") or contains(text(),"Größe")]]/following-sibling::div[@class="badge-dd svelte-bpc9sn"]//span[@class="multiline-clamp__text svelte-1a7gcr6"]/text()').get('').strip()
            data['size'] = f"{size_value} {size_unit}".strip()
            dt_text = labels['category']
            category_raw = selector.xpath(f'//dt[text()="{dt_text}"]/following-sibling::ul/li/div/text()').getall()
            category = ', '.join([c.strip() for c in category_raw if c.strip()])
            html_text = selector.get().lower()
            game_count = html_text.count(' game ') + html_text.count(' spiel')
            if game_count > 10:
                data['categories'] = 'games'
            else:
                data['categories'] = category
            age_value = selector.xpath('//div[@class="badge-dt svelte-bpc9sn"][.//span[contains(text(),"Ages") or contains(text(),"Alter")]]/following-sibling::div[@class="badge-dd svelte-bpc9sn"]//span[@class="svelte-km1qy2"]/text()').get('').strip()
            age_unit = selector.xpath('//div[@class="badge-dt svelte-bpc9sn"][.//span[contains(text(),"Ages") or contains(text(),"Alter")]]/following-sibling::div[@class="badge-dd svelte-bpc9sn"]//span[@class="multiline-clamp__text svelte-1a7gcr6"]/text()').get('').strip()
            data['age_rating'] = f"{age_value} {age_unit}".strip()
            data['languages'] = fix_encoding(selector.xpath(f'//dt[text()="{labels["languages"]}"]/following::div[1]/text()').get('').strip())
            data['in_app_purchases'] = bool(selector.xpath('//p[@class="attributes svelte-1bm25t" and contains(text(),"%s")]' % labels["in_app_purchases"]))
            cap_label = labels.get('compatibility', 'Compatibility')
            capabilities_raw = selector.xpath(f'//dt[contains(text(),"{cap_label}")]/following-sibling::details/ul/li/div/text()').getall()
            data['capabilities'] = fix_encoding(', '.join([c.strip() for c in capabilities_raw if c.strip()]))
            data['platforms'] = selector.css('div.all-platforms-names::text').get('').strip()

            price_elements = selector.xpath('//p[@class="attributes svelte-1bm25t"]/text()').getall()
            price = ''
            if price_elements:
                for elem in price_elements:
                    elem = elem.strip()
                    if '$' in elem or '€' in elem or 'Free' in elem or 'Kostenlos' in elem:
                        price = elem.split('·')[0].strip()
                        break
                if not price:
                    price = price_elements[-1].strip() if price_elements else 'Free'
            data['price'] = fix_encoding(price if price else 'Free')

            data['website'] = selector.xpath(f'//a[contains(text(),"{labels["developer_website"]}")]/@href').get('')
            desc = selector.xpath('//script[@id="software-application"]/text()').get()
            try:
                data['description'] = json.loads(desc).get('description', '').strip() if desc else ''
            except Exception:
                data['description'] = ''
            data['app_support'] = selector.xpath('//p[contains(text(),"accessibility features")]//a[@aria-label="Learn More"]/@href').get('')
            data['privacy_policy'] = selector.css('a[aria-label="Developer\'s Privacy Policy"]::attr(href)').get('')
            data['updated_date'] = selector.xpath('(//div[@class="metadata svelte-13339ih"])[1]/time/@datetime').get('').strip()
        except Exception as e:
            self.logger.error(f"Error extracting page data: {e}")
        return data

    def save_via_api(self, data):
        try:
            response = requests.post(self.insert_api_url, data=data, timeout=60, verify=False)
            if response.status_code == 200:
                try:
                    result = response.json()
                    if result.get('status') == 'success' or result.get('success'):
                        return True
                    else:
                        self.logger.error(f"✗ API error: {result.get('message', 'Unknown error')}")
                        return False
                except ValueError:
                    return "success" in response.text.lower()
            else:
                self.logger.error(f"✗ HTTP {response.status_code}")
                return False
        except Exception as e:
            self.logger.error(f"✗ API error: {e}")
            return False

    def closed(self, reason):
        if self.driver:
            self.driver.quit()
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        self.logger.info(f"🏁 SCRAPING COMPLETE")
        self.logger.info(f"Total apps scraped: {self.scraped_count}/{self.max_apps}")
        self.logger.info(f"Reason: {reason}")
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")