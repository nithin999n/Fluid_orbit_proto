import sys
import os

print("Hello from python")
print(f"CWD: {os.getcwd()}")
print(f"Path: {sys.path}")

try:
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    print("Added parent to path")
    from app.services.otp_service import otp_service
    print("Imported otp_service successfully")
except Exception as e:
    print(f"Error: {e}")
