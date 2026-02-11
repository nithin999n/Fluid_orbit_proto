
import asyncio
from app.database import async_session_maker
from app.models.shared_conversation import SharedConversation
from sqlalchemy import select
import json

async def inspect_db():
    async with async_session_maker() as session:
        result = await session.execute(select(SharedConversation).order_by(SharedConversation.created_at.desc()).limit(1))
        shared = result.scalars().first()
        if shared:
            print(f"Token: {shared.token}")
            print(f"Messages count: {len(shared.messages)}")
            for i, msg in enumerate(shared.messages):
                print(f"Message {i} role: {msg.get('role')}")
                products = msg.get('products', [])
                print(f"  Products count: {len(products)}")
                if products:
                    print(f"  First product keys: {products[0].keys()}")
                    print(f"  First product sample: {json.dumps(products[0], indent=2)}")
        else:
            print("No shared conversations found.")

if __name__ == "__main__":
    asyncio.run(inspect_db())
