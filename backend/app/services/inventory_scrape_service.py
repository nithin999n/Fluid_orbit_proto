"""
Inventory Scrape Service.

Scrapes product LISTING pages from all fashion retailers,
generates embeddings, and stores everything in MongoDB.

This is designed to be run as a background job to populate/refresh inventory.
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

from app.config import get_settings
from app.services.scraping_service import ScrapingService, FASHION_RETAILERS
from MongoDB.connection import save_products_batch

settings = get_settings()

# Configure logger
logger = logging.getLogger("inventory_scrape")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-8s | INVENTORY | %(message)s",
        datefmt="%H:%M:%S"
    ))
    logger.addHandler(handler)


@dataclass
class InventoryScrapeStats:
    """Statistics from a full inventory scrape run."""
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    total_retailers: int = 0
    successful_retailers: int = 0
    total_products_scraped: int = 0
    total_products_indexed: int = 0
    total_embeddings_created: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        if self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return (datetime.utcnow() - self.started_at).total_seconds()

    def to_dict(self) -> dict:
        return {
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_seconds": self.duration_seconds,
            "total_retailers": self.total_retailers,
            "successful_retailers": self.successful_retailers,
            "total_products_scraped": self.total_products_scraped,
            "total_products_indexed": self.total_products_indexed,
            "total_embeddings_created": self.total_embeddings_created,
            "errors": self.errors[:10],
            "success_rate": f"{(self.successful_retailers / max(1, self.total_retailers)) * 100:.1f}%"
        }


# Global state for tracking scrape status
_current_scrape: Optional[InventoryScrapeStats] = None
_last_scrape: Optional[InventoryScrapeStats] = None
_is_scraping: bool = False


def get_scrape_status() -> dict:
    """Get the current scraping status."""
    return {
        "is_scraping": _is_scraping,
        "current_scrape": _current_scrape.to_dict() if _current_scrape else None,
        "last_scrape": _last_scrape.to_dict() if _last_scrape else None,
    }


class InventoryScrapeService:
    """
    Service that scrapes product listing pages from all retailers
    and stores products in MongoDB with auto-generated embeddings.
    """

    def __init__(self):
        self.scraping_service = ScrapingService()

    async def save_to_mongodb(self, products: List[Dict[str, Any]]) -> int:
        """
        Save products to MongoDB with auto-generated embeddings.
        Replaces the old store_in_database() + store_in_vector_db() two-step.
        Runs synchronous PyMongo call in a thread executor.
        """
        if not products:
            return 0

        logger.info(f"Saving {len(products)} products to MongoDB...")
        loop = asyncio.get_event_loop()
        saved = await loop.run_in_executor(None, save_products_batch, products)
        logger.info(f"Saved {saved} products to MongoDB")
        return saved

    async def run_full_inventory_scrape(
        self,
        queries: Optional[List[str]] = None  # Kept for backward compatibility, ignored
    ) -> InventoryScrapeStats:
        """
        Run a complete inventory scrape:
        1. Scrape ALL retailer listing pages
        2. Save to MongoDB (embeddings auto-generated in batch)
        """
        global _current_scrape, _last_scrape, _is_scraping

        _is_scraping = True
        stats = InventoryScrapeStats()
        stats.total_retailers = len(FASHION_RETAILERS)
        _current_scrape = stats

        try:
            # Step 1: Scrape all retailers (listing pages)
            products, successful_retailers = await self.scraping_service.scrape_all_retailers()

            stats.successful_retailers = len(successful_retailers)
            stats.total_products_scraped = len(products)

            if not products:
                logger.warning("No products scraped. Aborting.")
                stats.completed_at = datetime.utcnow()
                _is_scraping = False
                _last_scrape = stats
                return stats

            logger.info(f"Total products scraped: {len(products)}")

            # Step 2: Save to MongoDB (embeddings generated automatically in batch)
            saved_count = await self.save_to_mongodb(products)
            stats.total_products_indexed = saved_count
            stats.total_embeddings_created = saved_count

            # Complete
            stats.completed_at = datetime.utcnow()

            logger.info("\n" + "=" * 60)
            logger.info("INVENTORY SCRAPE COMPLETE")
            logger.info("=" * 60)
            logger.info(f"   Duration: {stats.duration_seconds:.1f}s")
            logger.info(f"   Retailers: {stats.successful_retailers}/{stats.total_retailers}")
            logger.info(f"   Products Scraped: {stats.total_products_scraped}")
            logger.info(f"   Products Saved to MongoDB: {saved_count}")
            logger.info("=" * 60)

            return stats

        except Exception as e:
            logger.error(f"Full scrape error: {e}")
            if _current_scrape:
                _current_scrape.errors.append(str(e))
                _current_scrape.completed_at = datetime.utcnow()
            raise
        finally:
            _is_scraping = False
            _last_scrape = _current_scrape
            _current_scrape = None


# Singleton instance
_inventory_service: Optional[InventoryScrapeService] = None


def get_inventory_service() -> InventoryScrapeService:
    """Get or create the inventory scrape service singleton."""
    global _inventory_service
    if _inventory_service is None:
        _inventory_service = InventoryScrapeService()
    return _inventory_service


async def run_inventory_scrape_job(queries: Optional[List[str]] = None):
    """
    Job function to run the full inventory scrape.
    Can be called from the scheduler or manually.
    """
    service = get_inventory_service()
    return await service.run_full_inventory_scrape(queries)
