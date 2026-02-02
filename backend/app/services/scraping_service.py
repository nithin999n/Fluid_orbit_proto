"""
Scraping Service - Product Listing Page Scraper.

This service scrapes product LISTING pages (not search results) from fashion retailers.
It discovers all available products and indexes them to the database.
"""

import asyncio
from curl_cffi.requests import AsyncSession
import random
import re
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urljoin, urlparse
from datetime import datetime
from app.config import get_settings
import logging

settings = get_settings()

# Configure logger
logger = logging.getLogger("scraper")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-8s | SCRAPER | %(message)s",
        datefmt="%H:%M:%S"
    ))
    logger.addHandler(handler)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

# Fashion Retailers with PRODUCT LISTING pages (not search)
# Each retailer has category-based listing URLs
FASHION_RETAILERS = {
    "hm": {
        "name": "H&M",
        "domain": "hm.com",
        "listing_urls": [
            "https://www2.hm.com/en_us/men/products/view-all.html",
            "https://www2.hm.com/en_us/women/products/view-all.html",
            "https://www2.hm.com/en_us/men/products/t-shirts-tank-tops.html",
            "https://www2.hm.com/en_us/men/products/jeans.html",
            "https://www2.hm.com/en_us/women/products/dresses.html",
            "https://www2.hm.com/en_us/women/products/tops.html",
        ],
    },
    "asos": {
        "name": "ASOS",
        "domain": "asos.com",
        "listing_urls": [
            "https://www.asos.com/us/men/new-in/new-in-clothing/cat/?cid=6993",
            "https://www.asos.com/us/women/new-in/new-in-clothing/cat/?cid=2623",
            "https://www.asos.com/us/men/t-shirts-vests/cat/?cid=7616",
            "https://www.asos.com/us/men/jeans/cat/?cid=4208",
            "https://www.asos.com/us/women/dresses/cat/?cid=8799",
        ],
    },
    "nordstrom": {
        "name": "Nordstrom",
        "domain": "nordstrom.com",
        "listing_urls": [
            "https://www.nordstrom.com/browse/men/clothing",
            "https://www.nordstrom.com/browse/women/clothing",
            "https://www.nordstrom.com/browse/men/clothing/t-shirts",
            "https://www.nordstrom.com/browse/men/clothing/jeans",
            "https://www.nordstrom.com/browse/women/clothing/dresses",
        ],
    },
    "uniqlo": {
        "name": "UNIQLO",
        "domain": "uniqlo.com",
        "listing_urls": [
            "https://www.uniqlo.com/us/en/men/tops/t-shirts",
            "https://www.uniqlo.com/us/en/men/bottoms/jeans",
            "https://www.uniqlo.com/us/en/women/tops",
            "https://www.uniqlo.com/us/en/women/dresses-jumpsuits",
            "https://www.uniqlo.com/us/en/men/outerwear",
        ],
    },
    "zara": {
        "name": "Zara",
        "domain": "zara.com",
        "listing_urls": [
            "https://www.zara.com/us/en/man-shirts-l737.html",
            "https://www.zara.com/us/en/man-jeans-l659.html",
            "https://www.zara.com/us/en/woman-dresses-l1066.html",
            "https://www.zara.com/us/en/woman-tops-l1217.html",
        ],
    },
    "macys": {
        "name": "Macy's",
        "domain": "macys.com",
        "listing_urls": [
            "https://www.macys.com/shop/mens-clothing/mens-t-shirts",
            "https://www.macys.com/shop/mens-clothing/mens-jeans",
            "https://www.macys.com/shop/womens-clothing/womens-dresses",
            "https://www.macys.com/shop/womens-clothing/womens-tops",
        ],
    },
    "express": {
        "name": "Express",
        "domain": "express.com",
        "listing_urls": [
            "https://www.express.com/mens-clothing/tops/t-shirts-and-tanks/",
            "https://www.express.com/mens-clothing/jeans/",
            "https://www.express.com/womens-clothing/dresses/",
            "https://www.express.com/womens-clothing/tops/",
        ],
    },
    "gap": {
        "name": "Gap",
        "domain": "gap.com",
        "listing_urls": [
            "https://www.gap.com/browse/category.do?cid=5225",  # Men's T-shirts
            "https://www.gap.com/browse/category.do?cid=6998",  # Men's Jeans
            "https://www.gap.com/browse/category.do?cid=8792",  # Women's Dresses
            "https://www.gap.com/browse/category.do?cid=5736",  # Women's Tops
        ],
    },
    "old_navy": {
        "name": "Old Navy",
        "domain": "oldnavy.gap.com",
        "listing_urls": [
            "https://oldnavy.gap.com/browse/category.do?cid=1128487",  # Men's Graphic Tees
            "https://oldnavy.gap.com/browse/category.do?cid=1128516",  # Men's Jeans
            "https://oldnavy.gap.com/browse/category.do?cid=1128496",  # Women's Dresses
        ],
    },
    "abercrombie": {
        "name": "Abercrombie & Fitch",
        "domain": "abercrombie.com",
        "listing_urls": [
            "https://www.abercrombie.com/shop/us/mens-tees-and-henleys",
            "https://www.abercrombie.com/shop/us/mens-jeans",
            "https://www.abercrombie.com/shop/us/womens-dresses",
            "https://www.abercrombie.com/shop/us/womens-tops",
        ],
    },
    "hollister": {
        "name": "Hollister",
        "domain": "hollisterco.com",
        "listing_urls": [
            "https://www.hollisterco.com/shop/us/guys-graphic-tees",
            "https://www.hollisterco.com/shop/us/guys-jeans",
            "https://www.hollisterco.com/shop/us/girls-dresses-rompers",
        ],
    },
    "american_eagle": {
        "name": "American Eagle",
        "domain": "ae.com",
        "listing_urls": [
            "https://www.ae.com/us/en/c/men/tops/t-shirts/cat6430041",
            "https://www.ae.com/us/en/c/men/bottoms/jeans/cat6430048",
            "https://www.ae.com/us/en/c/women/dresses-jumpsuits/cat7010087",
        ],
    },
    "lululemon": {
        "name": "Lululemon",
        "domain": "shop.lululemon.com",
        "listing_urls": [
            "https://shop.lululemon.com/c/men-tops/_/N-8s5",
            "https://shop.lululemon.com/c/womens-leggings/_/N-8r6",
            "https://shop.lululemon.com/c/women-tops/_/N-8s7",
        ],
    },
    "everlane": {
        "name": "Everlane",
        "domain": "everlane.com",
        "listing_urls": [
            "https://www.everlane.com/collections/mens-tees",
            "https://www.everlane.com/collections/mens-jeans",
            "https://www.everlane.com/collections/womens-dresses",
            "https://www.everlane.com/collections/womens-tops",
        ],
    },
    "madewell": {
        "name": "Madewell",
        "domain": "madewell.com",
        "listing_urls": [
            "https://www.madewell.com/womens/clothing/dresses",
            "https://www.madewell.com/womens/clothing/jeans",
            "https://www.madewell.com/womens/clothing/tees-tops",
        ],
    },
    "jcrew": {
        "name": "J.Crew",
        "domain": "jcrew.com",
        "listing_urls": [
            "https://www.jcrew.com/c/mens/shirts_tops/tees",
            "https://www.jcrew.com/c/mens/denim",
            "https://www.jcrew.com/c/womens/dresses",
        ],
    },
    "anthropologie": {
        "name": "Anthropologie",
        "domain": "anthropologie.com",
        "listing_urls": [
            "https://www.anthropologie.com/dresses",
            "https://www.anthropologie.com/tops",
            "https://www.anthropologie.com/jeans",
        ],
    },
    "urban_outfitters": {
        "name": "Urban Outfitters",
        "domain": "urbanoutfitters.com",
        "listing_urls": [
            "https://www.urbanoutfitters.com/mens-t-shirts-polos",
            "https://www.urbanoutfitters.com/mens-jeans",
            "https://www.urbanoutfitters.com/womens-dresses",
        ],
    },
    "aritzia": {
        "name": "Aritzia",
        "domain": "aritzia.com",
        "listing_urls": [
            "https://www.aritzia.com/us/en/clothing/dresses",
            "https://www.aritzia.com/us/en/clothing/blouses-shirts",
            "https://www.aritzia.com/us/en/clothing/t-shirts",
        ],
    },
    "reformation": {
        "name": "Reformation",
        "domain": "thereformation.com",
        "listing_urls": [
            "https://www.thereformation.com/categories/dresses",
            "https://www.thereformation.com/categories/tops",
            "https://www.thereformation.com/categories/jeans",
        ],
    },
}


class ScrapingService:
    """
    Service for scraping product listing pages from fashion retailers.
    """
    
    def __init__(self):
        self.max_products_per_page = 50  # Max products to extract per listing page
        self.request_timeout = 20
    
    def _get_headers(self) -> Dict[str, str]:
        """Get randomized headers for requests."""
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Connection": "keep-alive",
        }
    
    async def scrape_retailer(self, retailer_key: str) -> Tuple[List[Dict[str, Any]], str]:
        """
        Scrape all listing pages for a single retailer.
        
        Returns: (products, retailer_name)
        """
        config = FASHION_RETAILERS.get(retailer_key)
        if not config:
            return [], "Unknown"
        
        retailer_name = config["name"]
        all_products = []
        
        for listing_url in config["listing_urls"]:
            try:
                products = await self._scrape_listing_page(
                    url=listing_url,
                    domain=config["domain"],
                    retailer_name=retailer_name,
                )
                all_products.extend(products)
                
                # Add small delay between pages
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.debug(f"Error scraping {listing_url}: {e}")
                continue
        
        # Deduplicate by URL
        seen_urls = set()
        unique_products = []
        for p in all_products:
            url = p.get("affiliate_url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique_products.append(p)
        
        logger.info(f"   {retailer_name}: {len(unique_products)} unique products")
        return unique_products, retailer_name
    
    async def _scrape_listing_page(
        self,
        url: str,
        domain: str,
        retailer_name: str,
    ) -> List[Dict[str, Any]]:
        """
        Scrape products from a single listing page.
        """
        products = []
        
        try:
            async with AsyncSession(
                impersonate="chrome124",
                headers=self._get_headers(),
                timeout=self.request_timeout
            ) as client:
                response = await client.get(url)
                
                if response.status_code != 200:
                    return []
                
                soup = BeautifulSoup(response.text, 'lxml')
                
                # Detect category from URL
                category = self._detect_category(url)
                
                # Generic product card selectors (covers most e-commerce sites)
                product_selectors = [
                    '.product-card',
                    '.product-item',
                    '.product-tile',
                    '.product-grid-item',
                    '[data-component="ProductCard"]',
                    '[data-testid="productCard"]',
                    'article.product',
                    '.hm-product-item',
                    '.c-product-tile',
                    '.product-list__item',
                    'li[data-pid]',
                    'div[data-product-id]',
                    '.productCard',
                    '.ProductCard',
                ]
                
                items = []
                for selector in product_selectors:
                    found = soup.select(selector)
                    if found:
                        items = found
                        break
                
                # Fallback: look for any product-like containers
                if not items:
                    items = soup.select('[class*="product"]')[:self.max_products_per_page]
                
                for item in items[:self.max_products_per_page]:
                    product = self._extract_product(item, domain, retailer_name, category)
                    if product:
                        products.append(product)
                
        except Exception as e:
            logger.debug(f"Scrape error for {url}: {e}")
        
        return products
    
    def _extract_product(
        self,
        item: BeautifulSoup,
        domain: str,
        retailer_name: str,
        category: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Extract product data from a product card element.
        """
        try:
            # Extract title
            title_selectors = [
                'h2', 'h3', 'h4',
                '[class*="title"]',
                '[class*="name"]',
                '[class*="Name"]',
                '.product-name',
                '.product-title',
                'a[class*="link"]',
                '.pdp-link',
            ]
            
            title = None
            for sel in title_selectors:
                el = item.select_one(sel)
                if el:
                    title = el.get_text(strip=True)
                    if title and len(title) > 3:
                        break
            
            if not title or len(title) < 3:
                return None
            
            # Extract price
            price_selectors = [
                '[class*="price"]',
                '[class*="Price"]',
                '.price',
                'span[data-price]',
                '.sale-price',
                '.current-price',
                '[data-product-price]',
            ]
            
            price = 0.0
            for sel in price_selectors:
                el = item.select_one(sel)
                if el:
                    price_text = el.get('data-price') or el.get('content') or el.get_text()
                    price = self._parse_price(price_text)
                    if price > 0:
                        break
            
            # Extract link
            link_el = item.select_one('a[href]')
            if not link_el:
                return None
            
            raw_link = link_el.get('href', '')
            if not raw_link or raw_link.startswith('#') or 'javascript' in raw_link:
                return None
            
            link = urljoin(f"https://{domain}", raw_link)
            
            # Extract image
            img_el = item.select_one('img')
            image_url = ""
            if img_el:
                image_url = (
                    img_el.get('src') or
                    img_el.get('data-src') or
                    img_el.get('data-lazy-src') or
                    ""
                )
                if image_url and not image_url.startswith('http'):
                    image_url = urljoin(f"https://{domain}", image_url)
            
            # Extract description (optional)
            desc_el = item.select_one('[class*="description"], [class*="desc"], p')
            description = ""
            if desc_el:
                description = desc_el.get_text(strip=True)[:200]
            
            if not description:
                description = f"{title} from {retailer_name}"
            
            return {
                "id": link,
                "title": title[:200],
                "description": description,
                "price": price,
                "image_url": image_url,
                "affiliate_url": link,
                "source": retailer_name,
                "category": category,
                "scraped_at": datetime.utcnow().isoformat(),
            }
            
        except Exception as e:
            return None
    
    def _detect_category(self, url: str) -> str:
        """Detect product category from URL."""
        url_lower = url.lower()
        
        category_keywords = {
            "t-shirts": ["t-shirt", "tshirt", "tee", "tops", "tank"],
            "jeans": ["jeans", "denim"],
            "dresses": ["dress", "dresses"],
            "shirts": ["shirt", "blouse"],
            "pants": ["pants", "trousers", "bottoms"],
            "jackets": ["jacket", "outerwear", "coat"],
            "shoes": ["shoes", "footwear", "sneakers"],
            "activewear": ["leggings", "athletic", "workout", "yoga"],
        }
        
        for category, keywords in category_keywords.items():
            for keyword in keywords:
                if keyword in url_lower:
                    return category
        
        return "fashion"
    
    def _parse_price(self, price_text: Any) -> float:
        """Parse price from various formats."""
        try:
            if not price_text:
                return 0.0
            
            text = str(price_text)
            # Remove currency symbols and commas
            text = text.replace('$', '').replace(',', '').replace('USD', '').strip()
            
            # Find first number pattern
            match = re.search(r'[\d]+\.?[\d]*', text)
            if match:
                return float(match.group())
            
            return 0.0
        except:
            return 0.0
    
    async def scrape_all_retailers(self) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Scrape ALL retailers asynchronously.
        
        Returns: (all_products, successful_retailers)
        """
        logger.info("=" * 60)
        logger.info("🚀 STARTING FULL INVENTORY SCRAPE")
        logger.info(f"   Total retailers: {len(FASHION_RETAILERS)}")
        logger.info("=" * 60)
        
        # Create tasks for all retailers
        tasks = [
            self.scrape_retailer(key)
            for key in FASHION_RETAILERS.keys()
        ]
        
        # Run all concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        all_products = []
        successful_retailers = []
        
        for result in results:
            if isinstance(result, Exception):
                continue
            
            products, retailer_name = result
            if products:
                all_products.extend(products)
                successful_retailers.append(retailer_name)
        
        # Deduplicate by title (rough)
        seen_titles = set()
        unique_products = []
        for p in all_products:
            title_key = re.sub(r'[^\w]', '', p.get('title', '').lower())
            if title_key and title_key not in seen_titles:
                seen_titles.add(title_key)
                unique_products.append(p)
        
        logger.info(f"\n📊 SCRAPE COMPLETE")
        logger.info(f"   Successful retailers: {len(successful_retailers)}")
        logger.info(f"   Total products: {len(unique_products)}")
        
        return unique_products, successful_retailers


# Export for backward compatibility
def get_fashion_retailers():
    """Get the list of configured fashion retailers."""
    return FASHION_RETAILERS
