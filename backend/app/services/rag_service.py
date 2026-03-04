"""
RAG Service - Simplified Pipeline.

Changes from original:
1. No LLM query rewriting - direct similarity search
2. Direct vector DB search as primary source
3. Cleaner LLM response generation
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
import asyncio
import openai
import json
import logging

from app.config import get_settings
from app.schemas.query import ParsedIntent
from app.services.scoring_service import ScoringService
from app.services.external_api_service import ExternalAPIService
from MongoDB.connection import both as mongo_search, save_products_batch
from MongoDB.formated_output import get_product_data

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
    RAG Service for product recommendations.

    Pipeline:
    1. Hybrid search (lexical + vector) on MongoDB Atlas
    2. Apply in-memory filters (budget, category) from parsed intent
    3. Score and rank results
    4. Generate LLM summary (optional)
    """

    # Minimum products before triggering external search
    MIN_PRODUCTS_THRESHOLD = 3

    def __init__(self):
        self.gemini_client = None
        self.openai_client = None
        self.scoring_service = ScoringService()
        self.external_api_service = ExternalAPIService()
        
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
        Search for products using MongoDB hybrid search (lexical + vector RRF).

        Pipeline:
        1. Hybrid search on MongoDB Atlas
        2. Apply in-memory budget/category filters
        3. Score results
        4. Return top matches
        """
        logger.info("=" * 50)
        logger.info(f"SEARCH: '{query}'")
        logger.info(f"   Intent: category={parsed_intent.category}, budget=${parsed_intent.budget_max or '∞'}")

        products = []
        data_source = "database"

        # Step 1: Hybrid search on MongoDB
        try:
            products = await self._hybrid_search(
                query=query,
                intent=parsed_intent,
                limit=max_results * 3,
            )
            logger.info(f"   Hybrid search returned {len(products)} results")
        except Exception as e:
            logger.error(f"   Hybrid search error: {e}")

        # Step 2: If insufficient results, trigger external search
        if len(products) < self.MIN_PRODUCTS_THRESHOLD:
            logger.warning(f"   Only {len(products)} products found (min: {self.MIN_PRODUCTS_THRESHOLD})")
            logger.info("   Triggering external search...")

            try:
                external_products = await self._search_and_index_products(
                    query=query,
                    intent=parsed_intent,
                    max_products=max_results * 2,
                )

                if external_products:
                    products.extend(external_products)
                    data_source = "external_search"
                    logger.info(f"   Added {len(external_products)} products from external search")
            except Exception as e:
                logger.error(f"   External search failed: {e}")

        if not products:
            logger.warning("   No products found anywhere")
            return self._empty_response("No products found. Try a different search term.")

        # Step 3: Score and rank products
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

        logger.info(f"   Returning {len(top_products)} products")

        return {
            "products": top_products,
            "total_found": len(scored_products),
            "data_source": data_source,
            "confidence_level": "high" if len(top_products) >= 3 else "medium",
            "disclaimer": None,
        }

    async def _hybrid_search(
        self,
        query: str,
        intent: ParsedIntent,
        limit: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid (lexical + vector) search via MongoDB Atlas RRF.
        Translates both() output to the flat product dicts expected by scoring_service.
        """
        try:
            loop = asyncio.get_event_loop()
            raw_results = await loop.run_in_executor(None, mongo_search, query, limit)
        except Exception as e:
            logger.error(f"MongoDB hybrid search error: {e}")
            return []

        if not raw_results:
            return []

        products = []
        for item in raw_results:
            doc = item.get("doc", {})
            price = doc.get("price")

            # Apply budget filters in-memory (MongoDB doesn't pre-filter like Qdrant)
            if intent.budget_max and price and float(price) > intent.budget_max:
                continue
            if intent.budget_min and price and float(price) < intent.budget_min:
                continue

            # Translate MongoDB field names → flat dict expected by scoring_service
            flat = {
                "title": doc.get("title"),
                "price": doc.get("price"),
                "currency": doc.get("currency", "USD"),
                "rating": doc.get("rating"),
                "image_url": doc.get("image_url"),
                "affiliate_url": doc.get("affiliate_url"),
                "source": doc.get("source"),
                "category": doc.get("category"),
                "brand": doc.get("brand"),
                "availability": doc.get("availability"),
                "return_policy": doc.get("return_policy"),
                # Translated names (scoring_service uses these)
                "description": doc.get("product_description", ""),
                "review_count": doc.get("rating_count"),
                "specs": doc.get("specs") or {"info": doc.get("info", "")},
                # Keep MongoDB-native names (for get_product_data() compatibility)
                "product_description": doc.get("product_description", ""),
                "rating_count": doc.get("rating_count"),
                "info": doc.get("info", ""),
                # Search metadata
                "similarity_score": item.get("score", 0.0),
                "id": str(doc.get("_id", "")),
            }
            products.append(flat)

        return products

    async def _search_and_index_products(
        self,
        query: str,
        intent: ParsedIntent,
        max_products: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Search external APIs for products and store them in MongoDB.

        Triggered when MongoDB has fewer than MIN_PRODUCTS_THRESHOLD results.
        """
        logger.info(f"   Searching external APIs for: '{query}'")

        # Search external APIs
        external_products = await self.external_api_service.search_products(
            query=query,
            category=intent.category,
            budget_max=intent.budget_max,
            platform="amazon",
        )

        if not external_products:
            logger.warning("   No products found from external APIs")
            return []

        logger.info(f"   Found {len(external_products)} products from external search")

        # Save to MongoDB (embeddings generated automatically in batch)
        try:
            loop = asyncio.get_event_loop()
            saved = await loop.run_in_executor(None, save_products_batch, external_products)
            logger.info(f"   Indexed {saved} new products to MongoDB")
        except Exception as e:
            logger.error(f"   Failed to index products to MongoDB: {e}")

        # Add similarity scores (high since they're fresh search results)
        for product in external_products:
            product["similarity_score"] = 0.85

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

        # Build rich product context using get_product_data()
        products_wrapped = [{"doc": p} for p in products[:5]]
        product_context = get_product_data(products_wrapped)
        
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

        # Build rich product context using get_product_data()
        products_wrapped = [{"doc": p} for p in products[:5]]
        product_context = get_product_data(products_wrapped)
        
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
