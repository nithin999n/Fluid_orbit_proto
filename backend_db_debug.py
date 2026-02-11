
import sqlite3
import json

def inspect_db():
    with open('debug_output.txt', 'w') as f:
        try:
            conn = sqlite3.connect('backend/shopgpt.db')
            cursor = conn.cursor()
            
            cursor.execute("SELECT token, messages FROM shared_conversations ORDER BY created_at DESC LIMIT 1")
            row = cursor.fetchone()
            
            if row:
                token, messages_json = row
                f.write(f"Token: {token}\n")
                try:
                    messages = json.loads(messages_json)
                    f.write(f"Messages count: {len(messages)}\n")
                    for i, msg in enumerate(messages):
                        f.write(f"Message {i} role: {msg.get('role')}\n")
                        products = msg.get('products')
                        if products is None:
                             f.write("  Products is None\n")
                        else:
                             f.write(f"  Products count: {len(products)}\n")
                             if products:
                                 f.write(f"  First product keys: {list(products[0].keys())}\n")
                                 f.write(f"  First product sample: {json.dumps(products[0], indent=2)}\n")
                except json.JSONDecodeError:
                    f.write("Error decoding messages JSON\n")
            else:
                f.write("No shared conversations found.\n")
                
            conn.close()
        except Exception as e:
            f.write(f"Error: {e}\n")

if __name__ == "__main__":
    inspect_db()
