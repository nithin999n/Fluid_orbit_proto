from pydantic import BaseModel, ValidationError
from typing import List, Optional
import json
from datetime import datetime

# Copied from backend/app/routers/share.py to avoid import issues for now
class ShareMessage(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None
    products: Optional[List[dict]] = None
    error: Optional[bool] = None
    details: Optional[str] = None
    clarification: Optional[dict] = None

class ShareEntireConversationRequest(BaseModel):
    messages: List[ShareMessage]
    preview: Optional[str] = None

# Test scenarios
def test_validation():
    print("Testing ShareMessage validation...")

    # Scenario 1: Minimal valid message
    print("\n1. Minimal valid message:")
    try:
        msg = ShareMessage(role="user", content="hello")
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)

    # Scenario 2: Message with products as None
    print("\n2. Message with products=None:")
    try:
        msg = ShareMessage(role="ai", content="here are products", products=None)
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)

    # Scenario 3: Message with products as empty list
    print("\n3. Message with products=[]:")
    try:
        msg = ShareMessage(role="ai", content="here are products", products=[])
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)

    # Scenario 4: Message with valid products
    print("\n4. Message with valid products:")
    try:
        products = [{"title": "Shoe", "price": 100}, {"title": "Shirt", "price": 50}]
        msg = ShareMessage(role="ai", content="here are products", products=products)
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)

    # Scenario 5: Message with invalid products (not a dict)
    print("\n5. Message with invalid products (list of strings):")
    try:
        products = ["invalid", "product"]
        # This SHOULD fail because products is List[dict]
        msg = ShareMessage(role="ai", content="here are products", products=products)
        print("Success:", msg)
    except ValidationError as e:
        print("Failed! (Expected failure)")
        print(e)
        
    # Scenario 6: Message with extra fields (should pass)
    print("\n6. Message with extra fields:")
    try:
        # Pydantic v2 default is ignore extra
        data = {"role": "user", "content": "hello", "extra_field": "ignore me"}
        msg = ShareMessage(**data)
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)
        
    # Scenario 7: Message with product containing null values
    print("\n7. Message with product containing nulls:")
    try:
        products = [{"title": "Shoe", "price": None}]
        msg = ShareMessage(role="ai", content="here are products", products=products)
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)

    # Scenario 8: Clarification field
    print("\n8. Message with clarification:")
    try:
        clarification = {
            "message": "Verify?",
            "widgets": [],
            "parsedSoFar": {}
        }
        msg = ShareMessage(role="ai", content="clarify", clarification=clarification)
        print("Success:", msg)
    except ValidationError as e:
        print("Failed:", e)

if __name__ == "__main__":
    test_validation()
