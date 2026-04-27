import os
import re
import uuid
import json
import time
import requests
import scrapy
from datetime import datetime
from dotenv import load_dotenv
import csv
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

PLAYSTORE_LABELS = {
    'en': {
        'reviews': 'reviews',
        'rating_for': 'Rated for',
        'downloads': 'Downloads',
        'email': 'Support email',
        'address': 'Address',
        'privacy_policy': 'Privacy Policy',
        'updated': 'Updated on',
        'buy': 'Buy',
        'platforms': 'Offered By',
        'category': 'Genre',
        'in_app_purchases': 'In-app purchases',
    },
    'de': {
        'reviews': 'Rezensionen',
        'rating_for': 'Bewertet mit',
        'downloads': 'Downloads',
        'email': 'Support-E-Mail-Adresse',
        'address': 'Adresse',
        'privacy_policy': 'Datenschutzerklärung',
        'updated': 'Aktualisiert am',
        'buy': 'kaufen',
        'platforms': 'Angeboten von',
        'category': 'Kategorie',
        'in_app_purchases': 'In-App-Käufe',
    }
}

PLATFORM_LABEL_MAP = {
    'en': {
        'phone_android': 'Phone',
        'tablet_android': 'Tablet',
        'tv_android': 'TV',
        'chromebook_android': 'Chromebook',
        'watch_android': 'Watch',
        'car_android': 'Car',
    },
    'de': {
        'phone_android': 'Telefon',
        'tablet_android': 'Tablet',
        'tv_android': 'Fernseher',
        'chromebook_android': 'Chromebook',
        'watch_android': 'Uhr',
        'car_android': 'Auto',
    }
}


class GooglePlayCombinedSpider(scrapy.Spider):
    name = "play122"

    start_urls = list(set([
        "https://play.google.com/store/apps/details?id=com.penly.penly",
        # "https://play.google.com/store/apps/details?id=com.ahchat.app",
        # "https://play.google.com/store/apps/details?id=app.meetya.oldpeople",
        # "https://play.google.com/store/apps/details?id=com.knkn.social",
        # "https://play.google.com/store/apps/details?id=live.hala",
        # "https://play.google.com/store/apps/details?id=com.yiny.chat",
        # "https://play.google.com/store/apps/details?id=com.helmsmanintl.migao"
    ]))

    custom_settings = {
        "FEED_EXPORT_ENCODING": "utf-8",
        "FEED_FORMAT": "jsonlines",
        "FEED_URI": "appstore_combined_apps1.jsonl",
    }

    # ──────────────────────────────────────────────────────────────
    # INIT
    # ──────────────────────────────────────────────────────────────
    def __init__(self, max_apps=None, *args, **kwargs):
        self._items = []
        super(GooglePlayCombinedSpider, self).__init__(*args, **kwargs)

        load_dotenv()
        self.username     = os.getenv('PLAYSTORE_USERNAME')
        self.password     = os.getenv('PLAYSTORE_PASSWORD')
        self.image_api_url = f"https://{self.username}:{self.password}@Your APi Url Here/api/store-image"
        self.app_api_url   = f"https://{self.username}:{self.password}@Your APi Url Here/api/insert-playstore-app"
        self.get_urls_api  = f"https://{self.username}:{self.password}@Your APi Url Here/api/get-playstore-apps-urls"

        self.scraped_count = 0
        self.max_apps      = int(max_apps) if max_apps else 1

        # URLs already stored in DB  → skip scraping, but visit for suggestions
        self.existing_urls = set()
        # URLs opened for suggestion-mining this session → prevents infinite loops
        self.visited_for_suggestions = set()
        # URLs fully processed (scraped) this session → hard skip
        self.processed_urls = set()

        print(f"=" * 60)
        print(f"🎯 TARGET: Scrape {self.max_apps} unique apps")
        print(f"=" * 60)
        print(f"Using USERNAME: {self.username}")
        print(f"Using PASSWORD: {self.password}")

        # Fetch existing URLs from API → write exist1.txt → populate existing_urls
        self.load_existing_urls()

    # ──────────────────────────────────────────────────────────────
    # URL LOADING HELPERS  (mirrors Apple spider exactly)
    # ──────────────────────────────────────────────────────────────
    def load_existing_urls(self):
        """Fetch already-stored URLs from API, save to exist1.txt, build blocklist."""
        try:
            print(f"\n📥 Fetching existing URLs from database...")
            resp = requests.get(self.get_urls_api, timeout=30)

            if resp.status_code == 200:
                api_urls = resp.json()
                if isinstance(api_urls, dict):
                    api_urls = api_urls.get("urls", [])
                elif not isinstance(api_urls, list):
                    api_urls = []

                with open('exist1.txt', 'w', encoding='utf-8') as f:
                    for url in api_urls:
                        if not url or not isinstance(url, str):
                            continue
                        base_url = url.strip().split('&hl=')[0]
                        if base_url:
                            self.existing_urls.add(base_url)
                            f.write(base_url + "\n")

                print(f"✓ Loaded {len(self.existing_urls)} existing URLs from database")
                print(f"✓ Saved to exist1.txt")
            else:
                print(f"⚠️  API returned status {resp.status_code}, loading from exist1.txt")
                self.load_from_exist_file()

        except Exception as e:
            print(f"⚠️  Error fetching URLs from API: {e}, loading from exist1.txt")
            self.load_from_exist_file()

    def load_from_exist_file(self):
        """Fallback: load blocklist from exist1.txt."""
        if os.path.exists('exist1.txt'):
            try:
                with open('exist1.txt', 'r', encoding='utf-8') as f:
                    for line in f:
                        url = line.strip()
                        if url:
                            self.existing_urls.add(url)
                print(f"✓ Loaded {len(self.existing_urls)} URLs from exist1.txt (fallback)")
            except Exception as e:
                print(f"⚠️  Error reading exist1.txt: {e}")
        else:
            print(f"📂 exist1.txt not found — starting fresh")

    def save_url_to_exist_file(self, url):
        """Append a successfully scraped URL to exist1.txt."""
        try:
            with open('exist1.txt', 'a', encoding='utf-8') as f:
                f.write(f"{url}\n")
        except Exception as e:
            self.logger.warning(f"Failed to append URL to exist1.txt: {e}")

    # ──────────────────────────────────────────────────────────────
    # SUGGESTION QUEUE  (mirrors Apple spider _queue_suggestions)
    # ──────────────────────────────────────────────────────────────
    def _queue_suggestions(self, urls):
        """
        Queue suggestion URLs for Scrapy to visit.

        NEW URL  → parse() will scrape it fully.
        KNOWN URL (in existing_urls) → parse() skips scraping but visits the
          page to mine ITS suggestions, chaining until new apps are found.

        visited_for_suggestions (session-only, starts empty) prevents opening
        the same page twice for suggestion-mining — avoiding infinite loops.
        """
        if self.scraped_count >= self.max_apps:
            return

        for url in urls:
            base_url = url.strip().split('&hl=')[0]
            if not base_url:
                continue

            # Already opened for suggestions this session → skip
            if base_url in self.visited_for_suggestions:
                continue

            # Mark immediately to prevent double-queuing
            self.visited_for_suggestions.add(base_url)

            is_new = (base_url not in self.existing_urls and
                      base_url not in self.processed_urls)

            self.logger.info(
                f"🔄 Queueing ({'NEW' if is_new else 'known-for-suggestions'}): {base_url}"
            )

            yield scrapy.Request(
                base_url,
                callback=self.parse,
                dont_filter=True,
                errback=self.handle_parse_error
            )

    # ──────────────────────────────────────────────────────────────
    # SCRAPY CLASSMETHOD
    # ──────────────────────────────────────────────────────────────
    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        return super(GooglePlayCombinedSpider, cls).from_crawler(crawler, *args, **kwargs)

    # ──────────────────────────────────────────────────────────────
    # SUGGESTION EXTRACTION
    # ──────────────────────────────────────────────────────────────
    def extract_app_urls_from_page(self, response):
        """Extract app URLs from the 'Similar apps' section."""
        urls = []
        app_links = response.css('a[class="Si6A0c nT2RTe"]::attr(href)').getall()

        for link in app_links:
            if '/store/apps/details?id=' in link:
                full_url = f"https://play.google.com{link}" if link.startswith('/') else link
                base_url = full_url.split('&hl=')[0]

                # Only queue if not already stored in DB and not visited this session
                if (base_url not in self.existing_urls and
                        base_url not in self.visited_for_suggestions):
                    urls.append(base_url)

        self.logger.info(f"🔗 Found {len(urls)} new suggestion URLs from page")
        return urls

    # ──────────────────────────────────────────────────────────────
    # PARSE — English page
    # ──────────────────────────────────────────────────────────────
    def parse(self, response):
        """Parse the English app page."""
        app_id   = response.url.split('=')[-1].split('&')[0]
        base_url = response.url.split('&hl=')[0]

        # Always extract suggestions first (before any skip decision)
        suggestion_urls = self.extract_app_urls_from_page(response)

        # ── KNOWN URL: skip scraping, mine suggestions only ──────────────
        if base_url in self.existing_urls:
            self.logger.info(
                f"⏭️  KNOWN – skipping scrape, mining {len(suggestion_urls)} suggestions: {app_id}"
            )
            if self.scraped_count < self.max_apps:
                yield from self._queue_suggestions(suggestion_urls)
            return

        # ── Already fully processed this session: hard skip ──────────────
        if base_url in self.processed_urls:
            self.logger.info(f"⏭️  Already processed this session: {app_id}")
            return

        # ── Reached scrape limit ─────────────────────────────────────────
        if self.scraped_count >= self.max_apps:
            self.logger.info(f"🎯 Reached target of {self.max_apps} apps. Stopping.")
            return

        # Mark as processed this session
        self.processed_urls.add(base_url)

        self.logger.info(f"")
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        self.logger.info(f"📱 App {self.scraped_count + 1}/{self.max_apps}: {app_id}")
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        de_url  = f"https://play.google.com/store/apps/details?id={app_id}&hl=de"
        en_data = self.extract_page_data(response, 'en')

        meta = {
            'app_id':          app_id,
            'en_url':          response.url,
            'de_url':          de_url,
            'en_data':         en_data,
            'base_url':        base_url,
            'suggestion_urls': suggestion_urls,
        }

        yield scrapy.Request(
            de_url,
            callback=self.parse_de_page,
            errback=self.handle_de_error,
            meta=meta,
            dont_filter=True
        )

    # ──────────────────────────────────────────────────────────────
    # PARSE — German page
    # ──────────────────────────────────────────────────────────────
    def parse_de_page(self, response):
        """Parse the German app page and combine data."""
        meta = response.meta

        if response.status == 200:
            app_name_element = response.xpath('//span[@itemprop="name"]/text()').get()
            is_valid_page    = bool(app_name_element)

            if not is_valid_page:
                self.logger.warning(f"No app name on German page for {meta['app_id']}")

            has_german_ui = (
                response.xpath('//div[text()="Bewertungen"]').get() or
                response.xpath('//div[text()="Downloads"]').get() or
                response.xpath('//span[contains(text(),"Bewertet mit")]').get()
            )

            error_indicators = [
                '//title[contains(text(),"404")]',
                '//title[contains(text(),"Not Found")]',
                '//h1[contains(text(),"nicht gefunden")]',
                '//div[contains(@class, "error") and contains(text(),"nicht verfügbar")]',
            ]
            has_error = any(response.xpath(i).get() for i in error_indicators)

            if is_valid_page and has_german_ui and not has_error:
                de_data = self.extract_page_data(response, 'de')
                self.logger.info(f"✓ German data extracted for {meta['app_id']}")
            else:
                self.logger.warning(f"German page invalid for {meta['app_id']}, EN-only")
                de_data = self.get_empty_data()
        else:
            self.logger.warning(f"German page status {response.status} for {meta['app_id']}")
            de_data = self.get_empty_data()

        yield from self._finalize(meta, de_data)

    # ──────────────────────────────────────────────────────────────
    # FINALIZE — save + queue suggestions  (mirrors Apple spider)
    # ──────────────────────────────────────────────────────────────
    def _finalize(self, meta, de_data):
        """Save item to API, update exist1.txt, queue next suggestions."""
        item = self.create_combined_item(meta['en_data'], de_data, meta['en_url'])

        self.scraped_count += 1
        api_success = self.save_via_api(item)

        if api_success:
            self.logger.info(
                f"✓✓✓ App {self.scraped_count}/{self.max_apps} saved: {item['appName']} ✓✓✓"
            )
            # Persist to blocklist so future runs and this session both skip it
            base_url = meta.get('base_url', meta['en_url'].split('&hl=')[0])
            self.existing_urls.add(base_url)
            self.save_url_to_exist_file(base_url)
        else:
            self.logger.error(
                f"✗✗✗ Failed to save {self.scraped_count}/{self.max_apps}: {item['appName']} ✗✗✗"
            )

        yield item
        self._items.append(item)
        # Queue next suggestions via the unified helper
        if self.scraped_count < self.max_apps:
            yield from self._queue_suggestions(meta.get('suggestion_urls', []))

    # ──────────────────────────────────────────────────────────────
    # ERROR HANDLERS
    # ──────────────────────────────────────────────────────────────
    def handle_de_error(self, failure):
        """Handle errors when requesting German page."""
        meta = failure.request.meta
        self.logger.error(f"Failed to fetch German page for {meta['app_id']}: {failure.value}")
        yield from self._finalize(meta, self.get_empty_data())

    def handle_parse_error(self, failure):
        """Handle errors when parsing English page."""
        self.logger.error(f"Failed to parse page: {failure.request.url}")
        self.logger.error(f"Error: {failure.value}")

    # ──────────────────────────────────────────────────────────────
    # DATA HELPERS
    # ──────────────────────────────────────────────────────────────
    def get_empty_data(self):
        return {
            'image_path': '', 'description': '', 'short_description': '',
            'price': '', 'platforms': '', 'compatibility': '',
            'category': '', 'images_path': '', 'in_app_purchases': '',
        }

    def create_combined_item(self, en_data, de_data, en_url):
        en_data['in_app_purchases'] = '1' if en_data.get('in_app_purchases') else '0'
        de_data['in_app_purchases'] = '1' if de_data.get('in_app_purchases') else '0'
        return {
            'appName':            en_data.get('app_name', ''),
            'imagePathEn':        en_data.get('image_path', ''),
            'imagePathDe':        de_data.get('image_path', ''),
            'publishedBy':        en_data.get('published_by', ''),
            'reviews':            en_data.get('reviews', ''),
            'ratingFor':          en_data.get('rating_for', ''),
            'downloads':          en_data.get('downloads', ''),
            'website':            en_data.get('website', ''),
            'email':              en_data.get('email', ''),
            'address':            en_data.get('address', ''),
            'descriptionEn':      en_data.get('description', ''),
            'descriptionDe':      de_data.get('description', ''),
            'shortDescriptionEn': en_data.get('short_description', '') or en_data.get('description', ''),
            'shortDescriptionDe': de_data.get('short_description', '') or de_data.get('description', ''),  
            # 'short_description_en': en_data.get('short_description', '') or en_data.get('description', ''),
            # 'short_description_de': de_data.get('short_description', '') or de_data.get('description', ''),
            'privacyPolicy':      en_data.get('privacy_policy', ''),
            'updatedDate':        en_data.get('updated_date', ''),
            'priceEn':            en_data.get('price', ''),
            'priceDe':            de_data.get('price', ''),
            'platformsEn':        en_data.get('platforms', ''),
            'platformsDe':        de_data.get('platforms', ''),
            'compatibilityEn':    en_data.get('compatibility', ''),
            'compatibilityDe':    de_data.get('compatibility', ''),
            'categoryEn':         en_data.get('category', ''),
            'categoryDe':         de_data.get('category', ''),
            'imagesPathEn':       en_data.get('images_path', ''),
            'imagesPathDe':       de_data.get('images_path', ''),
            'inAppPurchasesEn':   en_data.get('in_app_purchases', ''),
            'inAppPurchasesDe':   de_data.get('in_app_purchases', ''),
            'url':                en_url,
        }

    def extract_page_data(self, response, lang):
        labels = PLAYSTORE_LABELS[lang]
        data   = {}
        try:
            image_url = response.css(".Mqg6jb.Mhrnjf img::attr(src)").get()
            if not image_url:
                image_url = response.xpath('//div[@class="l8YSdd"]/img/@src').get()
            data['image_path'] = self.store_image_via_api(image_url) if image_url else ""

            data['app_name']     = response.xpath('//span[@itemprop="name"]/text()').get(default="").strip()
            data['published_by'] = response.css(".auoIOc span::text").get(default="").strip()

            data['reviews'] = response.xpath(
                f'//div[contains(text(),"{labels["reviews"]}")]/text()').get(default="")
            data['ratings'] = response.css(".TT9eCd::text").get(default="")

            data['downloads'] = response.xpath(
                f'//div[text()="{labels["downloads"]}"]/preceding-sibling::div[1]/text()').get(default="")
            # Rating for (age rating)
            rating_for_xpath = f'//span[contains(text(),"{labels["rating_for"]}")]/text()'
            data['rating_for'] = response.xpath(rating_for_xpath).get(default="")
            if not data['rating_for']:
                data['rating_for'] = response.xpath('//img[@alt="Altersfreigabe"]/@src').get(default="")
            
            # data['rating_for'] = response.xpath(
            #     f'//span[contains(text(),"{labels["rating_for"]}")]/text()').get(default="")
            # if not data['rating_for']:
            #     data['rating_for'] = response.xpath(
            #         '//img[@alt="Altersfreigabe"]/@src').get(default="")

            data['website'] = response.xpath(
                '//a[@class="Si6A0c RrSxVb" and contains(@aria-label,"Website")]/@href').get(default="")
            data['email']   = response.xpath(
                f'//div[text()="{labels["email"]}"]/following-sibling::div[1]/text()').get(default="")
            # data['address'] = response.xpath(
            #     f'//div[text()="{labels["address"]}"]/following-sibling::div[1]/text()').get(default="")
            address_parts = response.xpath('//div[@class="HhKIQc"]//div/text()').getall()
            clean_parts = [p.strip() for p in address_parts if p.strip()]
            data['address'] = " ".join(clean_parts[2:]) if len(clean_parts) > 2 else ""

            description_list = response.xpath('//div[@data-g-id="description"]//text()').getall()
            data['description'] = " ".join(description_list).strip() if description_list else ""

            # Short description — try dedicated sources first, fallback to first sentence of description
            short_desc = response.xpath('//meta[@name="description"]/@content').get(default="").strip()
            if not short_desc:
                short_desc = response.css('div[jsname="sngebd"]::text').get(default="").strip()
            if not short_desc:
                short_desc = response.xpath('//div[@itemprop="description"]//text()').get(default="").strip()
            if not short_desc and data['description']:
                short_desc = re.split(r'(?<=[.!?])\s', data['description'], maxsplit=1)[0]

            data['short_description'] = short_desc

            data['privacy_policy'] = response.xpath(
                f'//a[div/div[text()="{labels["privacy_policy"]}"]]/@href').get(default="")
            data['updated_date']   = response.xpath(
                f'//div[text()="{labels["updated"]}"]/following::div[1]/text()').get(default="")

            # data['price'] = response.xpath(
            #     f'//button[@data-disable-idom="true" and contains(@aria-label,"{labels["buy"]}")]/@aria-label'
            # ).get(default="") or "Free"

            # NEW:
            raw_price = response.xpath(
                f'//button[@data-disable-idom="true" and contains(@aria-label,"{labels["buy"]}")]/@aria-label'
            ).get(default="")
            data['price'] = self.parse_price(raw_price, lang)
            # platforms_list = response.css('span[jsname="o9vyuc"] i::text').getall()
            # data['platforms'] = ", ".join([p.strip() for p in platforms_list if p.strip()]) if platforms_list else ""
            # data['compatibility'] = data['platforms']  # Same as platforms


            platforms_list = response.css('span[jsname="o9vyuc"] i::text').getall()
            platform_map = PLATFORM_LABEL_MAP.get(lang, {})
            mapped = [platform_map.get(p.strip(), p.strip()) for p in platforms_list if p.strip()]
            data['platforms'] = ", ".join(mapped) if mapped else ""
            data['compatibility'] = data['platforms']
            

            data['in_app_purchases'] = response.xpath(
                f'//span[text()="{labels["in_app_purchases"]}"]/text()').get(default="")

            data['category'] = response.xpath(
                '//a[@itemprop="genre" and contains(@href, "category")]/span/text()').get(default="")
            category_link = response.xpath(
                '//a[@itemprop="genre" and contains(@href, "category")]/span/@href').get()
            if not data['category']:
                category_link    = response.css('[itemprop="genre"] [jsname="hSRGPd"]::attr(href)').get()
                data['category'] = response.css(
                    '[itemprop="genre"] [jsname="hSRGPd"]::attr(aria-label)').get(default="")
            if category_link and "/game_" in category_link.lower():
                data['category'] = "Games" if lang == 'en' else "Spiele"

            images_links    = response.css(
                '[class="aoJE7e qwPPwf"] [role="listitem"] [class="Atcj9b"] img::attr(src)').getall()
            images_paths    = [p for p in (self.store_image_via_api(l) for l in images_links) if p]
            data['images_path'] = ", ".join(images_paths)

        except Exception as e:
            self.logger.error(f"Error extracting data for {lang}: {e}")
            data = self.get_empty_data()
            if lang == 'en':
                data.update({k: '' for k in [
                    'app_name', 'published_by', 'reviews', 'rating_for',
                    'downloads', 'website', 'email', 'address',
                    'privacy_policy', 'updated_date',
                ]})
        return data

    def store_image_via_api(self, image_url):
        if not image_url:
            return ""
        try:
            response = requests.post(self.image_api_url, data={"url": image_url}, timeout=30)
            if response.status_code == 200:
                jr = response.json()
                if jr.get("status") == "success":
                    return jr.get("url", "")
            else:
                self.logger.warning(f"Image API Error: {response.status_code}")
        except Exception as e:
            self.logger.warning(f"Error storing image: {e}")
        return ""

    def save_via_api(self, item):
        try:
            response = requests.post(self.app_api_url, data=item, timeout=60)
            if response.status_code == 200:
                try:
                    jr = response.json()
                    if jr.get("status") == "success" or jr.get("success"):
                        return True
                    self.logger.error(f"API error for {item['appName']}: {jr}")
                    return False
                except ValueError:
                    return "success" in response.text.lower()
            self.logger.error(f"API status {response.status_code} for {item['appName']}")
            return False
        except requests.exceptions.Timeout:
            self.logger.error(f"API timeout for {item['appName']}")
            return False
        except Exception as e:
            self.logger.error(f"API error for {item['appName']}: {e}")
            return False

    # ──────────────────────────────────────────────────────────────
    # CLOSED
    # ──────────────────────────────────────────────────────────────
    def closed(self, reason):
        self.logger.info(f"")
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        self.logger.info(f"🏁 SCRAPING COMPLETE")
        self.logger.info(f"Total apps scraped:         {self.scraped_count}/{self.max_apps}")
        self.logger.info(f"Total existing URLs loaded: {len(self.existing_urls)}")
        self.logger.info(f"Reason: {reason}")
        self.logger.info(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        if not self._items:
            self.logger.info("No items to export.")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fieldnames = list(self._items[0].keys())

        # ── CSV Export ───────────────────────────────────────────────
        csv_path = f"playstore_apps_{timestamp}.csv"
        try:
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(self._items)
            self.logger.info(f"📄 CSV saved: {csv_path}")
        except Exception as e:
            self.logger.error(f"CSV export failed: {e}")

        # ── Excel Export ─────────────────────────────────────────────
        xlsx_path = f"playstore_apps_{timestamp}.xlsx"
        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Apps"

            header_font    = Font(name="Arial", bold=True, color="FFFFFF")
            header_fill    = PatternFill("solid", fgColor="2E86AB")
            header_align   = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell_font      = Font(name="Arial", size=10)
            cell_align     = Alignment(vertical="top", wrap_text=True)

            # Header row
            for col_idx, field in enumerate(fieldnames, start=1):
                cell = ws.cell(row=1, column=col_idx, value=field)
                cell.font    = header_font
                cell.fill    = header_fill
                cell.alignment = header_align

            ws.row_dimensions[1].height = 30

            # Data rows
            for row_idx, item in enumerate(self._items, start=2):
                for col_idx, field in enumerate(fieldnames, start=1):
                    cell = ws.cell(row=row_idx, column=col_idx, value=item.get(field, ""))
                    cell.font      = cell_font
                    cell.alignment = cell_align
                ws.row_dimensions[row_idx].height = 20

            # Auto-fit column widths (capped at 50)
            for col_idx, field in enumerate(fieldnames, start=1):
                max_len = max(
                    len(str(field)),
                    *(len(str(item.get(field, "") or "")) for item in self._items)
                )
                ws.column_dimensions[
                    openpyxl.utils.get_column_letter(col_idx)
                ].width = min(max_len + 2, 50)

            # Freeze header row
            ws.freeze_panes = "A2"

            wb.save(xlsx_path)
            self.logger.info(f"📊 Excel saved: {xlsx_path}")
        except Exception as e:
            self.logger.error(f"Excel export failed: {e}")