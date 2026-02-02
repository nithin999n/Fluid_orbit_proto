"""
RAG Service - Simplified Pipeline.

Changes from original:
1. No LLM query rewriting - direct similarity search
2. Direct vector DB search as primary source
3. Cleaner LLM response generation
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models
import openai
import json
import logging

from app.config import get_settings
from app.schemas.query import ParsedIntent
from app.services.scoring_service import ScoringService
from app.services.local_embedding_service import LocalEmbeddingService
from app.services.external_api_service import ExternalAPIService
from app.services.inventory_scrape_service import get_inventory_service

settings = get_settings()

# Configure RAG logger
logger = logging.getLogger("rag_service")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-8s | RAG | %(message)s",
        datefmt="%H:%M:%S"
    ))
    logger.addHandler(handler)


class RAGService:
    """
    Simplified RAG Service for product recommendations.
    
    Pipeline:
    1. Embed user query using local embeddings
    2. Similarity search on Qdrant vector database
    3. Apply filters (budget, category) from parsed intent
    4. Score and rank results
    5. Generate LLM summary (optional)
    """
    
    # Minimum similarity score to consider a result relevant
    SIMILARITY_THRESHOLD = 0.3
    
    # Minimum products before triggering external search
    MIN_PRODUCTS_THRESHOLD = 3
    
    # Collection name in Qdrant
    COLLECTION_NAME = "inventory_products"
    
    def __init__(self):
        self.qdrant_client = None
        self.gemini_client = None
        self.openai_client = None
        self.scoring_service = ScoringService()
        self.embedding_service = LocalEmbeddingService()
        self.external_api_service = ExternalAPIService()
        
        # Initialize Qdrant client
        if settings.qdrant_path:
            try:
                self.qdrant_client = QdrantClient(path=settings.qdrant_path)
                logger.info(f"✅ Qdrant connected (local: {settings.qdrant_path})")
            except Exception as e:
                logger.error(f"Qdrant init error: {e}")
        elif settings.qdrant_url:
            try:
                self.qdrant_client = QdrantClient(url=settings.qdrant_url)
                logger.info(f"✅ Qdrant connected (url: {settings.qdrant_url})")
            except Exception as e:
                logger.error(f"Qdrant init error: {e}")
        
        # Initialize LLM client
        self.model_name = "gpt-4o-mini"  # Default fallback
        
        # Try Gemini first (preferred)
        if settings.gemini_api_key:
            try:
                from google import genai
                self.gemini_client = genai.Client(api_key=settings.gemini_api_key)
                self.model_name = "gemini-2.0-flash"
                logger.info(f"✅ LLM: Gemini ({self.model_name})")
            except Exception as e:
                logger.warning(f"Gemini init error: {e}")
        
        # Fallback to Ollama (local)
        if not self.gemini_client and settings.use_local_llm:
            try:
                self.openai_client = openai.AsyncOpenAI(
                    base_url=settings.ollama_base_url,
                    api_key="ollama"
                )
                self.model_name = "llama3.2:3b"
                logger.info(f"✅ LLM: Ollama ({self.model_name})")
            except Exception as e:
                logger.warning(f"Ollama init error: {e}")
        
        # Final fallback to OpenAI
        if not self.openai_client and not self.gemini_client and settings.openai_api_key:
            self.openai_client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
            self.model_name = "gpt-4o-mini"
            logger.info(f"✅ LLM: OpenAI ({self.model_name})")

    async def search_products(
        self,
        query: str,
        parsed_intent: ParsedIntent,
        max_results: int = 10,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        Search for products using direct similarity search.
        
        Pipeline:
        1. Embed query
        2. Search Qdrant with filters
        3. Score results
        4. Return top matches
        """
        logger.info("=" * 50)
        logger.info(f"🔍 SEARCH: '{query}'")
        logger.info(f"   Intent: category={parsed_intent.category}, budget=${parsed_intent.budget_max or '∞'}")
        
        products = []
        data_source = "database"
        
        # Step 1: Generate query embedding
        query_embedding = await self.embedding_service.embed_query(query)
        
        if query_embedding is None:
            logger.error("Failed to generate query embedding")
            return self._empty_response()
        
        logger.info(f"   ✅ Query embedded (dim={len(query_embedding)})")
        
        # Step 2: Search Qdrant with filters
        if self.qdrant_client:
            try:
                products = await self._vector_search(
                    embedding=query_embedding,
                    intent=parsed_intent,
                    limit=max_results * 3,  # Get extra for filtering
                    offset=offset,
                )
                logger.info(f"   ✅ Vector search returned {len(products)} results")
            except Exception as e:
                logger.error(f"   ❌ Vector search error: {e}")
        
        # Step 3: If insufficient results, trigger external search
        if len(products) < self.MIN_PRODUCTS_THRESHOLD:
            logger.warning(f"   ⚠️ Only {len(products)} products found (min: {self.MIN_PRODUCTS_THRESHOLD})")
            logger.info("   🔄 Triggering external search...")
            
            try:
                external_products = await self._search_and_index_products(
                    query=query,
                    intent=parsed_intent,
                    max_products=max_results * 2,
                )
                
                if external_products:
                    # Merge with existing products (if any)
                    products.extend(external_products)
                    data_source = "external_search"
                    logger.info(f"   ✅ Added {len(external_products)} products from external search")
            except Exception as e:
                logger.error(f"   ❌ External search failed: {e}")
        
        if not products:
            logger.warning("   ⚠️ No products found anywhere")
            return self._empty_response("No products found. Try a different search term.")
        
        # Step 4: Score and rank products
        scored_products = self.scoring_service.score_products(
            products=products,
            intent=parsed_intent,
        )
        
        # Sort by final score
        scored_products.sort(
            key=lambda x: x.get("scores", {}).get("final_score", 0),
            reverse=True
        )
        
        # Take top results
        top_products = scored_products[:max_results]
        
        logger.info(f"   ✅ Returning {len(top_products)} products")
        
        return {
            "products": top_products,
            "total_found": len(scored_products),
            "data_source": data_source,
            "confidence_level": "high" if len(top_products) >= 3 else "medium",
            "disclaimer": None,
        }

    async def _vector_search(
        self,
        embedding: List[float],
        intent: ParsedIntent,
        limit: int = 30,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Perform similarity search on Qdrant vector database.
        """
        if not self.qdrant_client:
            return []
        
        # Build filter conditions
        filter_conditions = []
        
        # Category filter (use text match for flexibility)
        if intent.category:
            filter_conditions.append(
                qdrant_models.FieldCondition(
                    key="category",
                    match=qdrant_models.MatchValue(value=intent.category),
                )
            )
        
        # Budget filter (max price)
        if intent.budget_max:
            filter_conditions.append(
                qdrant_models.FieldCondition(
                    key="price",
                    range=qdrant_models.Range(lte=intent.budget_max),
                )
            )
        
        # Budget filter (min price)
        if intent.budget_min:
            filter_conditions.append(
                qdrant_models.FieldCondition(
                    key="price",
                    range=qdrant_models.Range(gte=intent.budget_min),
                )
            )
        
        # Build search filter
        search_filter = None
        if filter_conditions:
            search_filter = qdrant_models.Filter(must=filter_conditions)
        
        try:
            # Perform search
            results = self.qdrant_client.query_points(
                collection_name=self.COLLECTION_NAME,
                query=embedding,
                query_filter=search_filter,
                limit=limit,
                offset=offset,
                with_payload=True,
            )
            
            # Convert to product dicts
            products = []
            for point in results.points:
                if point.score >= self.SIMILARITY_THRESHOLD:
                    product = dict(point.payload)
                    product["similarity_score"] = point.score
                    product["id"] = str(point.id)
                    products.append(product)
            
            return products
            
        except Exception as e:
            logger.error(f"Qdrant search error: {e}")
            return []

    async def _search_and_index_products(
        self,
        query: str,
        intent: ParsedIntent,
        max_products: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Search external APIs for products, embed them, and store in database.
        
        This is triggered when local database has fewer than MIN_PRODUCTS_THRESHOLD results.
        
        Returns:
            List of products with similarity scores added
        """
        logger.info(f"   🌐 Searching external APIs for: '{query}'")
        
        # Step 1: Search external APIs
        external_products = await self.external_api_service.search_products(
            query=query,
            category=intent.category,
            budget_max=intent.budget_max,
            platform="amazon",  # Uses Google Shopping via SerpAPI
        )
        
        if not external_products:
            logger.warning("   ⚠️ No products found from external APIs")
            return []
        
        logger.info(f"   ✅ Found {len(external_products)} products from external search")
        
        # Step 2: Get inventory service and embed/store products
        inventory_service = get_inventory_service()
        
        # Generate embeddings
        product_embeddings = await inventory_service.embed_products(external_products)
        
        if not product_embeddings:
            logger.warning("   ⚠️ Failed to generate embeddings")
            return external_products[:max_products]
        
        # Store in both databases
        await inventory_service.store_in_database(external_products)
        await inventory_service.store_in_vector_db(product_embeddings)
        
        logger.info(f"   ✅ Indexed {len(product_embeddings)} new products to database")
        
        # Add similarity scores (default high since they're fresh search results)
        for product in external_products:
            product["similarity_score"] = 0.85  # High score for direct search results
        
        return external_products[:max_products]

    async def get_recommendations(
        self,
        query: str,
        parsed_intent: ParsedIntent,
        max_results: int = 5,
    ) -> Dict[str, Any]:
        """
        Get product recommendations with LLM summary.
        """
        # Search products
        search_result = await self.search_products(query, parsed_intent, max_results)
        products = search_result["products"]
        
        # Generate LLM summary
        summary = ""
        if products:
            summary = await self._generate_summary(query, products, parsed_intent)
        
        return {
            "recommendations": [{"product": p, "rank": i + 1} for i, p in enumerate(products)],
            "summary": summary,
            "data_source": search_result["data_source"],
            "confidence_level": search_result["confidence_level"],
            "disclaimer": search_result["disclaimer"],
        }

    async def stream_chat_response(
        self,
        query: str,
        products: List[Dict[str, Any]],
        intent: ParsedIntent,
    ):
        """
        Stream LLM response for chat interface.
        """
        if not products:
            yield "No products found matching your search criteria."
            return
        
        if not self.gemini_client and not self.openai_client:
            yield self._generate_fallback_summary(products)
            return
        
        # Build concise product context
        product_context = "\n".join([
            f"- {p.get('title', 'Unknown')} (${p.get('price', 0)}, {p.get('source', 'Unknown')})"
            for p in products[:5]
        ])
        
        prompt = f"""You are a helpful shopping assistant. The user searched for: "{query}"

Found products:
{product_context}

Give a brief (2-3 sentences) helpful response about these options. Mention the best value if clear. Be conversational and concise."""

        try:
            if self.gemini_client:
                # Stream with Gemini
                response = self.gemini_client.models.generate_content_stream(
                    model=self.model_name,
                    contents=prompt,
                )
                for chunk in response:
                    if chunk.text:
                        yield chunk.text
            elif self.openai_client:
                # Stream with OpenAI/Ollama
                stream = await self.openai_client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    stream=True,
                    max_tokens=200,
                )
                async for chunk in stream:
                    if chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
                        
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield self._generate_fallback_summary(products)

    async def _generate_summary(
        self,
        query: str,
        products: List[Dict[str, Any]],
        intent: ParsedIntent,
    ) -> str:
        """
        Generate a summary using LLM.
        """
        if not self.gemini_client and not self.openai_client:
            return self._generate_fallback_summary(products)
        
        product_context = "\n".join([
            f"- {p.get('title', 'Unknown')} (${p.get('price', 0)})"
            for p in products[:5]
        ])
        
        prompt = f"""User searched for: "{query}"
Products found:
{product_context}

Write a 2-sentence summary of the best options. Be helpful and concise."""

        try:
            if self.gemini_client:
                response = self.gemini_client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                )
                return response.text.strip()
            elif self.openai_client:
                response = await self.openai_client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=150,
                )
                return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Summary generation error: {e}")
            return self._generate_fallback_summary(products)
        
        return ""

    def _generate_fallback_summary(self, products: List[Dict[str, Any]]) -> str:
        """Generate summary without LLM."""
        if not products:
            return "No products found matching your criteria."
        
        count = len(products)
        cheapest = min(products, key=lambda x: x.get("price", float("inf")))
        
        return f"Found {count} products. Best value: {cheapest.get('title', 'Unknown')} at ${cheapest.get('price', 0)}."

    def _empty_response(self, message: str = None) -> Dict[str, Any]:
        """Return empty response structure."""
        return {
            "products": [],
            "total_found": 0,
            "data_source": "none",
            "confidence_level": "low",
            "disclaimer": message or "No products found.",
        }

    # Legacy method for backward compatibility with query router
    async def refine_query(self, query: str, history: List[Dict[str, str]]) -> str:
        """
        Legacy method - now just returns the query as-is.
        Query refinement is no longer done via LLM.
        """
        return query
