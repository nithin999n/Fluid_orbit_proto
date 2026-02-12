import asyncio
import sys
import os
from datetime import datetime, timedelta

# Add backend to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.services.otp_service import otp_service, otp_store, OTPData

# Mock send_otp_email to avoid sending real emails
def mock_send_otp_email(email, otp, username="User"):
    print(f"    [MOCK] Email sent to {email} with OTP: {otp}")
    return True

# Patch the module
import app.services.otp_service
app.services.otp_service.send_otp_email = mock_send_otp_email

async def test_otp_flow():
    print("--- Starting OTP Flow Test ---")
    email = "test@example.com"
    
    # 1. Send OTP
    print(f"\n1. Requesting OTP for {email}...")
    start_time = datetime.utcnow()
    result = await otp_service.send_otp(email)
    print(f"   Result: {result}")
    
    if not result["success"]:
        print("   FAILED to send OTP")
        return

    # Check OTP store
    stored_data = otp_store.get(email)
    if not stored_data:
        print("   FAILED: OTP not found in store")
        return
    
    print(f"   OTP Stored: {stored_data.otp}")
    print(f"   Expires at: {stored_data.expires}")
    
    expiry_minutes = (stored_data.expires - start_time).total_seconds() / 60
    print(f"   Expiry duration: {expiry_minutes:.2f} minutes")
    
    # 2. Verify Correct OTP
    print(f"\n2. Verifying with correct OTP: {stored_data.otp}")
    verify_result = await otp_service.verify_otp(email, stored_data.otp, skip_delete=True) # Skip delete to test expiry next
    print(f"   Result: {verify_result}")
    
    if not verify_result["success"]:
        print("   FAILED: Correct OTP was rejected")

    # 3. Simulate Expiration
    print("\n3. Simulating Expiration (Moving expiry time to past)")
    # set expires to 1 minute ago
    expired_data = OTPData(otp=stored_data.otp, expires=datetime.utcnow() - timedelta(minutes=1), attempts=0)
    otp_store.set(email, expired_data)
    
    expired_verify_result = await otp_service.verify_otp(email, stored_data.otp)
    print(f"   Result: {expired_verify_result}")
    
    if not expired_verify_result["success"] and "expired" in expired_verify_result["message"].lower():
        print("   SUCCESS: Expired OTP was rejected correctly")
    else:
        print("   FAILED: Expired OTP was NOT rejected correctly or wrong message")

if __name__ == "__main__":
    asyncio.run(test_otp_flow())
