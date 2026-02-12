import asyncio
import sys
import os
from datetime import datetime, timedelta

# Add backend to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.services.otp_service import otp_service, otp_store, OTPData

# Mock send_otp_email to avoid sending real emails
def mock_send_otp_email(email, otp, username="User"):
    with open("verification_log.txt", "a") as f:
        f.write(f"[MOCK] Email sent to {email} with OTP: {otp}\n")
    return True

# Patch the module
import app.services.otp_service
app.services.otp_service.send_otp_email = mock_send_otp_email

async def test_otp_flow():
    with open("verification_result.txt", "w") as f:
        f.write("--- Starting OTP Flow Test ---\n")
        
        email = "test_verify@example.com"
        
        # 1. Send OTP
        f.write(f"\n1. Requesting OTP for {email}...\n")
        start_time = datetime.utcnow()
        result = await otp_service.send_otp(email)
        f.write(f"   Result: {result}\n")
        
        if not result["success"]:
            f.write("   FAILED to send OTP\n")
            return

        # Check OTP store
        stored_data = otp_store.get(email)
        if not stored_data:
            f.write("   FAILED: OTP not found in store\n")
            return
        
        f.write(f"   OTP Stored: {stored_data.otp}\n")
        f.write(f"   Expires at: {stored_data.expires}\n")
        
        expiry_minutes = (stored_data.expires - start_time).total_seconds() / 60
        f.write(f"   Expiry duration: {expiry_minutes:.2f} minutes\n")
        
        if 3.9 <= expiry_minutes <= 4.1:
            f.write("   SUCCESS: Expiry is approx 4 minutes\n")
        else:
            f.write(f"   FAILURE: Expiry is NOT 4 minutes (expected 4.0)\n")
        
        # 2. Verify Correct OTP
        f.write(f"\n2. Verifying with correct OTP: {stored_data.otp}\n")
        verify_result = await otp_service.verify_otp(email, stored_data.otp, skip_delete=True)
        f.write(f"   Result: {verify_result}\n")
        
        if not verify_result["success"]:
            f.write("   FAILED: Correct OTP was rejected\n")

        # 3. Simulate Expiration
        f.write("\n3. Simulating Expiration (Moving expiry time to past)\n")
        # set expires to 1 minute ago
        expired_data = OTPData(otp=stored_data.otp, expires=datetime.utcnow() - timedelta(minutes=1), attempts=0)
        otp_store.set(email, expired_data)
        
        expired_verify_result = await otp_service.verify_otp(email, stored_data.otp)
        f.write(f"   Result: {expired_verify_result}\n")
        
        if not expired_verify_result["success"] and "expired" in expired_verify_result["message"].lower():
            f.write("   SUCCESS: Expired OTP was rejected correctly\n")
        else:
            f.write("   FAILED: Expired OTP was NOT rejected correctly or wrong message\n")

if __name__ == "__main__":
    try:
        asyncio.run(test_otp_flow())
    except Exception as e:
         with open("verification_result.txt", "a") as f:
            f.write(f"\nCRITICAL ERROR: {e}\n")
