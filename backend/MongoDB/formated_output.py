def get_product_data(products_data):
    """
    Formats product data into a text prompt for LLM to determine the best product.
    Handles missing fields and deduplicates products.

    Args:
        products_data: List of items from both() output ([{"doc": {...}, "score": ...}])
                       or flat product dicts directly.

    Returns:
        str: Formatted prompt for LLM
    """
    # Deduplicate products based on title (case-insensitive)
    seen_titles = set()
    unique_products = []

    for item in products_data:
        # Support both {"doc": {...}} format (from both()) and flat dict format
        if isinstance(item, dict) and "doc" in item:
            metadata = item["doc"]
        else:
            metadata = item

        title = metadata.get('title', '').strip().lower()

        # Skip if we've seen this title or if it's empty
        if title and title not in seen_titles:
            seen_titles.add(title)
            unique_products.append(metadata)

    # Format each product
    prompt_parts = []

    for idx, product in enumerate(unique_products, 1):
        # Title
        title = product.get('title', 'Untitled Product')
        prompt_parts.append(f"\n### Product {idx}: {title}")

        # Price and Currency
        price = product.get('price', 'N/A')
        currency = product.get('currency', '')
        if price != 'N/A' and currency:
            prompt_parts.append(f"- **Price:** {currency} {price}")
        elif price != 'N/A':
            prompt_parts.append(f"- **Price:** {price}")
        else:
            prompt_parts.append(f"- **Price:** Not available")

        # Specs (from info field)
        specs = product.get('info', '').strip()
        if specs:
            if len(specs) > 200:
                specs = specs[:200] + "..."
            prompt_parts.append(f"- **Specs:** {specs}")
        else:
            prompt_parts.append(f"- **Specs:** Not available")

        # Description (shortened)
        description = product.get('product_description', '').strip()
        if description:
            if len(description) > 300:
                description = description[:300] + "..."
            prompt_parts.append(f"- **Description:** {description}")
        else:
            prompt_parts.append(f"- **Description:** Not available")

        # Rating
        rating = product.get('rating')
        rating_count = product.get('rating_count')
        if rating and rating_count:
            prompt_parts.append(f"- **Rating:** {rating}/5 ({rating_count} reviews)")
        elif rating:
            prompt_parts.append(f"- **Rating:** {rating}/5")

        # Availability
        availability = product.get('availability', '').strip()
        if availability and availability != 'N/A':
            prompt_parts.append(f"- **Availability:** {availability}")

        # Return Policy
        return_policy = product.get('return_policy', '').strip()
        if return_policy:
            prompt_parts.append(f"- **Return Policy:** {return_policy}")

    return "\n".join(prompt_parts)
