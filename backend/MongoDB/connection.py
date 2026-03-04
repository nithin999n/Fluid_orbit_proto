from pymongo import MongoClient
from sentence_transformers import SentenceTransformer
from datetime import datetime
import logging
import os

logger = logging.getLogger(__name__)

# Lazy-loaded singletons
_client = None
_collection = None
_model = None

# Fields to search in Atlas Search lexical index
SEARCH_PATH_FIELDS = [
    "title", "product_description", "availability", "currency",
    "info", "price", "rating", "rating_count", "return_policy",
    "category", "brand", "source"
]

# Fields to strip from returned documents (large internal fields)
FIELDS_TO_EXCLUDE = {"embedding"}


def _get_connection_string() -> str:
    """Get MongoDB connection string from app config or env fallback."""
    try:
        from app.config import get_settings
        settings = get_settings()
        uri = settings.mongodb_uri
        if uri:
            return uri
    except Exception:
        pass
    return os.environ.get("MONGODB_URI") or os.environ.get("CONNECTION_STRING", "")


def _get_db_names():
    """Get database and collection names from app config or defaults."""
    try:
        from app.config import get_settings
        settings = get_settings()
        return settings.mongodb_database, settings.mongodb_collection
    except Exception:
        return "shopping", "testing"


def get_collection():
    """Get (or lazily initialize) the MongoDB collection."""
    global _client, _collection
    if _collection is not None:
        return _collection
    connection_string = _get_connection_string()
    if not connection_string:
        raise RuntimeError("MongoDB connection string not configured. Set MONGODB_URI in .env")
    _client = MongoClient(connection_string, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000)
    db_name, coll_name = _get_db_names()
    _collection = _client[db_name][coll_name]
    return _collection


def get_model():
    """Get (or lazily initialize) the SentenceTransformer model."""
    global _model
    if _model is None:
        _model = SentenceTransformer('all-MiniLM-L6-v2')
    return _model


def _generate_embedding(product_dict: dict) -> list:
    """
    Generate a 384-dim embedding from product fields.
    Single source of truth for embedding generation.
    """
    title = product_dict.get("title", "")
    description = product_dict.get("product_description", "") or product_dict.get("description", "")
    info = product_dict.get("info", "") or str(product_dict.get("specs", ""))
    combined = f"Title: {title}. Description: {description}. Info: {info}."
    return get_model().encode(combined).tolist()


def search_products_lexical(query_text, limit=5):
    """Lexical search using text index."""
    collection = get_collection()
    pipeline = [
        {
            "$search": {
                "index": "lexical",
                "text": {
                    "query": query_text,
                    "path": SEARCH_PATH_FIELDS,
                    "fuzzy": {"maxEdits": 1}
                }
            }
        },
        {
            "$addFields": {
                "score": {"$meta": "searchScore"}
            }
        },
        {
            "$limit": limit
        }
    ]
    results = collection.aggregate(pipeline)
    return list(results)


def search_products_vector(query_text, limit=5):
    """Vector search using embeddings."""
    collection = get_collection()
    query_embedding = get_model().encode(query_text).tolist()

    pipeline = [
        {
            "$vectorSearch": {
                "index": "vector",
                "path": "embedding",
                "queryVector": query_embedding,
                "numCandidates": limit * 10,
                "limit": limit
            }
        },
        {
            "$addFields": {
                "score": {"$meta": "vectorSearchScore"}
            }
        }
    ]
    results = collection.aggregate(pipeline)
    return list(results)


def both(query_text, limit=5):
    """Hybrid search using Reciprocal Rank Fusion (RRF) to combine lexical and vector searches."""
    collection = get_collection()

    pipeline = [
        {
            "$search": {
                "index": "lexical",
                "text": {
                    "query": query_text,
                    "path": SEARCH_PATH_FIELDS,
                    "fuzzy": {"maxEdits": 1}
                }
            }
        },
        {
            "$addFields": {
                "score": {"$meta": "searchScore"}
            }
        },
        {
            "$limit": limit * 2
        }
    ]
    lexical_results = list(collection.aggregate(pipeline))

    query_embedding = get_model().encode(query_text).tolist()

    pipeline = [
        {
            "$vectorSearch": {
                "index": "vector",
                "path": "embedding",
                "queryVector": query_embedding,
                "numCandidates": limit * 10 * 2,
                "limit": limit * 2
            }
        },
        {
            "$addFields": {
                "score": {"$meta": "vectorSearchScore"}
            }
        }
    ]
    vector_results = list(collection.aggregate(pipeline))

    # Reciprocal Rank Fusion scoring
    k = 60
    rrf_scores = {}

    for rank, doc in enumerate(lexical_results, start=1):
        # Preserve all fields except large internal ones (embedding)
        l_data = {key: v for key, v in doc.items() if key not in FIELDS_TO_EXCLUDE}
        doc_id = str(doc['_id'])
        rrf_scores[doc_id] = {
            'doc': l_data,
            'score': 0.8 / (k + rank)
        }

    for rank, doc in enumerate(vector_results, 1):
        # Preserve all fields except large internal ones (embedding)
        v_data = {key: v for key, v in doc.items() if key not in FIELDS_TO_EXCLUDE}
        doc_id = str(doc['_id'])
        vector_score = 1 / (k + rank)

        if doc_id in rrf_scores:
            rrf_scores[doc_id]['score'] += vector_score
        else:
            rrf_scores[doc_id] = {
                'doc': v_data,
                'score': vector_score
            }

    sorted_results = sorted(rrf_scores.values(), key=lambda x: x['score'], reverse=True)[:limit]
    return sorted_results


def save_product(product_dict: dict) -> str:
    """
    Save a single product to MongoDB with auto-generated embedding.
    Upserts based on affiliate_url (primary deduplication key) or title.
    Returns a string identifier for the saved document.
    """
    collection = get_collection()
    now = datetime.utcnow()

    mongo_doc = {
        "title": product_dict.get("title", "Unknown Product"),
        "product_description": product_dict.get("description") or product_dict.get("product_description", ""),
        "category": product_dict.get("category"),
        "brand": product_dict.get("brand"),
        "source": product_dict.get("source", "unknown"),
        "external_id": product_dict.get("external_id") or product_dict.get("id"),
        "price": product_dict.get("price"),
        "currency": product_dict.get("currency", "USD"),
        "rating": product_dict.get("rating"),
        "rating_count": product_dict.get("review_count") or product_dict.get("rating_count"),
        "specs": product_dict.get("specs"),
        "info": str(product_dict.get("specs", "")) if product_dict.get("specs") else product_dict.get("info", ""),
        "image_url": product_dict.get("image_url"),
        "affiliate_url": product_dict.get("affiliate_url"),
        "availability": product_dict.get("availability"),
        "return_policy": product_dict.get("return_policy"),
        "last_updated": now,
    }

    mongo_doc["embedding"] = _generate_embedding(mongo_doc)

    filter_key = (
        {"affiliate_url": mongo_doc["affiliate_url"]}
        if mongo_doc.get("affiliate_url")
        else {"title": mongo_doc["title"]}
    )

    result = collection.update_one(
        filter_key,
        {"$set": mongo_doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )

    return str(result.upserted_id) if result.upserted_id else str(filter_key)


def save_products_batch(products: list) -> int:
    """
    Save multiple products to MongoDB with batch embedding generation.
    Generates all embeddings in a single model.encode() call for efficiency.
    Returns count of successfully saved products.
    """
    if not products:
        return 0

    collection = get_collection()
    model = get_model()
    now = datetime.utcnow()

    # Map all products to MongoDB document format (without embeddings first)
    mongo_docs = []
    for p in products:
        mongo_docs.append({
            "title": p.get("title", "Unknown Product"),
            "product_description": p.get("description") or p.get("product_description", ""),
            "category": p.get("category"),
            "brand": p.get("brand"),
            "source": p.get("source", "unknown"),
            "external_id": p.get("external_id") or p.get("id"),
            "price": p.get("price"),
            "currency": p.get("currency", "USD"),
            "rating": p.get("rating"),
            "rating_count": p.get("review_count") or p.get("rating_count"),
            "specs": p.get("specs"),
            "info": str(p.get("specs", "")) if p.get("specs") else p.get("info", ""),
            "image_url": p.get("image_url"),
            "affiliate_url": p.get("affiliate_url"),
            "availability": p.get("availability"),
            "return_policy": p.get("return_policy"),
            "last_updated": now,
        })

    # Batch encode all products in a single model call (far faster than per-product)
    combined_texts = [
        f"Title: {d['title']}. Description: {d['product_description']}. Info: {d['info']}."
        for d in mongo_docs
    ]
    embeddings = model.encode(combined_texts, batch_size=32).tolist()

    saved = 0
    for doc, embedding in zip(mongo_docs, embeddings):
        try:
            doc["embedding"] = embedding
            filter_key = (
                {"affiliate_url": doc["affiliate_url"]}
                if doc.get("affiliate_url")
                else {"title": doc["title"]}
            )
            collection.update_one(
                filter_key,
                {"$set": doc, "$setOnInsert": {"created_at": now}},
                upsert=True,
            )
            saved += 1
        except Exception as e:
            logger.warning(f"Failed to save product '{doc.get('title')}': {e}")

    return saved


def comparision(search_term):
    """Run hybrid search and print formatted results with timing (for testing)."""
    import time
    both_time = time.time()
    print("\n=== Lexical + Vector Results ===")
    result = both(search_term)
    if not result:
        print(f"No results found for '{search_term}'")
    else:
        for doc in result:
            print(f"Score: {doc.get('score'):.2f} | Name: {doc['doc'].get('title')}")
        print(f'Time: {time.time() - both_time}')
        print('=' * 70)
        print()
