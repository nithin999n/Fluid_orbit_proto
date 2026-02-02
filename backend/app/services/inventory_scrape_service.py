"""
Inventory Scrape Service.

Scrapes product LISTING pages from all fashion retailers,
generates embeddings, and stores everything in the database.

This is designed to be run as a background job to populate/refresh inventory.
"""

import asyncio
import uuid
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field

from app.config import get_settings
from app.services.scraping_service import ScrapingService, FASHION_RETAILERS
from app.services.local_embedding_service import LocalEmbeddingService
from app.database import async_session_maker
from app.models.product import Product

from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models
from sqlalchemy import select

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
    Service that scrapes product listing pages from all retailers,
    generates embeddings, and stores products in both SQLite and Qdrant.
    """
    
    COLLECTION_NAME = "inventory_products"
    EMBEDDING_BATCH_SIZE = 50
    
    def __init__(self):
        self.scraping_service = ScrapingService()
        self.embedding_service = LocalEmbeddingService()
        self.qdrant_client = self._init_qdrant()
    
    def _init_qdrant(self) -> Optional[QdrantClient]:
        """Initialize Qdrant client."""
        try:
            if settings.qdrant_path:
                return QdrantClient(path=settings.qdrant_path)
            elif settings.qdrant_url:
                return QdrantClient(url=settings.qdrant_url)
        except Exception as e:
            logger.error(f"Failed to initialize Qdrant: {e}")
        return None
    
    async def _ensure_collection(self):
        """Ensure the Qdrant collection exists with correct dimensions."""
        if not self.qdrant_client:
            return
        
        embedding_dim = self.embedding_service.EMBEDDING_DIM  # 384
        
        try:
            try:
                coll_info = self.qdrant_client.get_collection(self.COLLECTION_NAME)
                if coll_info.config.params.vectors.size != embedding_dim:
                    logger.warning(f"Collection dim mismatch. Recreating...")
                    self.qdrant_client.delete_collection(self.COLLECTION_NAME)
                    raise Exception("Recreate needed")
            except Exception:
                logger.info(f"Creating '{self.COLLECTION_NAME}' collection (dim={embedding_dim})...")
                self.qdrant_client.create_collection(
                    collection_name=self.COLLECTION_NAME,
                    vectors_config=qdrant_models.VectorParams(
                        size=embedding_dim,
                        distance=qdrant_models.Distance.COSINE,
                    ),
                )
        except Exception as e:
            logger.error(f"Collection setup error: {e}")
    
    async def embed_products(
        self,
        products: List[Dict[str, Any]]
    ) -> List[Tuple[Dict[str, Any], List[float]]]:
        """Generate embeddings for all products."""
        if not products:
            return []
        
        logger.info(f"🧠 Generating embeddings for {len(products)} products...")
        
        # Prepare texts for embedding
        texts = []
        for p in products:
            text = f"{p.get('title', '')} {p.get('description', '')} {p.get('category', '')} {p.get('source', '')}"
            if p.get('price'):
                text += f" Price: ${p.get('price')}"
            texts.append(text)
        
        # Batch embed
        all_embeddings = []
        for i in range(0, len(texts), self.EMBEDDING_BATCH_SIZE):
            batch = texts[i:i + self.EMBEDDING_BATCH_SIZE]
            embeddings = await self.embedding_service.embed_texts(batch)
            all_embeddings.extend(embeddings)
            
            batch_num = i // self.EMBEDDING_BATCH_SIZE + 1
            total_batches = (len(texts) - 1) // self.EMBEDDING_BATCH_SIZE + 1
            logger.info(f"   Embedded batch {batch_num}/{total_batches}")
        
        # Pair products with embeddings
        results = []
        for product, embedding in zip(products, all_embeddings):
            if embedding is not None:
                results.append((product, embedding))
        
        logger.info(f"   ✅ Generated {len(results)} embeddings")
        return results
    
    async def store_in_database(
        self,
        products: List[Dict[str, Any]]
    ) -> int:
        """Store products in SQLite/PostgreSQL database."""
        if not products:
            return 0
        
        logger.info(f"💾 Storing {len(products)} products in database...")
        stored = 0
        
        async with async_session_maker() as session:
            for product in products:
                try:
                    # Generate unique ID based on URL
                    product_url = product.get('affiliate_url') or product.get('id', '')
                    product_id = str(uuid.uuid5(uuid.NAMESPACE_URL, product_url))
                    
                    # Check if exists
                    existing = await session.execute(
                        select(Product).where(Product.id == product_id)
                    )
                    existing_product = existing.scalar_one_or_none()
                    
                    if existing_product:
                        # Update existing
                        existing_product.title = product.get('title', existing_product.title)
                        existing_product.price = product.get('price')
                        existing_product.image_url = product.get('image_url')
                        existing_product.last_updated = datetime.utcnow()
                    else:
                        # Create new
                        new_product = Product(
                            id=product_id,
                            external_id=product.get('id'),
                            source=product.get('source', 'unknown'),
                            title=product.get('title', 'Unknown Product'),
                            description=product.get('description'),
                            category=product.get('category', 'fashion'),
                            brand=product.get('brand'),
                            price=product.get('price'),
                            rating=product.get('rating'),
                            review_count=product.get('review_count'),
                            image_url=product.get('image_url'),
                            affiliate_url=product.get('affiliate_url'),
                        )
                        session.add(new_product)
                    
                    stored += 1
                    
                except Exception as e:
                    logger.debug(f"Error storing product: {e}")
                    continue
            
            await session.commit()
        
        logger.info(f"   ✅ Stored {stored} products in database")
        return stored
    
    async def store_in_vector_db(
        self,
        product_embeddings: List[Tuple[Dict[str, Any], List[float]]]
    ) -> int:
        """Store products with embeddings in Qdrant vector database."""
        if not self.qdrant_client or not product_embeddings:
            return 0
        
        await self._ensure_collection()
        
        logger.info(f"📦 Indexing {len(product_embeddings)} products in Qdrant...")
        
        points = []
        for product, embedding in product_embeddings:
            try:
                product_url = product.get('affiliate_url') or product.get('id', '')
                point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, product_url))
                
                payload = {
                    "title": product.get("title"),
                    "description": product.get("description"),
                    "price": product.get("price"),
                    "rating": product.get("rating"),
                    "image_url": product.get("image_url"),
                    "affiliate_url": product.get("affiliate_url"),
                    "source": product.get("source"),
                    "category": product.get("category", "fashion"),
                    "indexed_at": datetime.utcnow().isoformat(),
                }
                
                points.append(
                    qdrant_models.PointStruct(
                        id=point_id,
                        vector=embedding,
                        payload=payload,
                    )
                )
            except Exception as e:
                logger.debug(f"Error preparing point: {e}")
                continue
        
        if points:
            try:
                # Batch upsert
                batch_size = 100
                for i in range(0, len(points), batch_size):
                    batch = points[i:i + batch_size]
                    self.qdrant_client.upsert(
                        collection_name=self.COLLECTION_NAME,
                        points=batch,
                    )
                logger.info(f"   ✅ Indexed {len(points)} products in Qdrant")
            except Exception as e:
                logger.error(f"Qdrant upsert error: {e}")
                return 0
        
        return len(points)
    
    async def run_full_inventory_scrape(
        self,
        queries: Optional[List[str]] = None  # Kept for backward compatibility, ignored
    ) -> InventoryScrapeStats:
        """
        Run a complete inventory scrape:
        1. Scrape ALL retailer listing pages
        2. Generate embeddings for all products
        3. Store in SQLite database
        4. Store in Qdrant vector database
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
            
            logger.info(f"📋 Total products scraped: {len(products)}")
            
            # Step 2: Generate embeddings
            product_embeddings = await self.embed_products(products)
            stats.total_embeddings_created = len(product_embeddings)
            
            # Step 3 & 4: Store in DB and Vector DB concurrently
            db_task = self.store_in_database(products)
            vector_task = self.store_in_vector_db(product_embeddings)
            
            db_stored, vector_indexed = await asyncio.gather(db_task, vector_task)
            stats.total_products_indexed = vector_indexed
            
            # Complete
            stats.completed_at = datetime.utcnow()
            
            logger.info("\n" + "=" * 60)
            logger.info("🎉 INVENTORY SCRAPE COMPLETE")
            logger.info("=" * 60)
            logger.info(f"   Duration: {stats.duration_seconds:.1f}s")
            logger.info(f"   Retailers: {stats.successful_retailers}/{stats.total_retailers}")
            logger.info(f"   Products Scraped: {stats.total_products_scraped}")
            logger.info(f"   Embeddings: {stats.total_embeddings_created}")
            logger.info(f"   DB Stored: {db_stored}")
            logger.info(f"   Vector Indexed: {stats.total_products_indexed}")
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
