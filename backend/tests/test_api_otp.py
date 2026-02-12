import requests
import time
import sys
import os

BASE_URL = "http://localhost:8000"
EMAIL = "api_test_user@example.com"
DEBUG_LOG = "d:/ENUID-BACKEND/Fluid_orbit_proto/backend/otp_debug.log"

def get_latest_otp(email):
    """Read logs to find the OTP for the given email."""
    if not os.path.exists(DEBUG_LOG):
        print(f"Debug log not found at {DEBUG_LOG}")
        return None
        
    found_otp = None
    with open(DEBUG_LOG, "r") as f:
        for line in f:
            if f"EMAIL: {email}" in line:
                # Format: EMAIL: ... OTP: <code...>\n
                parts = line.strip().split("OTP: ")
                if len(parts) > 1:
                    found_otp = parts[1].strip()
    return found_otp

def test_api_flow():
    print(f"Testing OTP Flow on {BASE_URL} for {EMAIL}")
    
    # 1. Clear previous logs for this email locally (conceptually) 
    # Actually we just look for the last one after we send request.
    
    # 2. Send OTP
    print("1. Sending OTP...")
    try:
        resp = requests.post(f"{BASE_URL}/auth/otp/send", json={"email": EMAIL, "username": "ApiTest"})
        print(f"   Status: {resp.status_code}")
        print(f"   Response: {resp.json()}")
        
        if resp.status_code == 429:
            print("   ⚠️ Rate limited. User might be testing aggressively.")
            return

        if resp.status_code != 200:
            print("   ❌ Failed to send OTP")
            return
            
    except Exception as e:
        print(f"   ❌ Connection failed: {e}")
        return

    # 3. Read OTP from response (Debug mode)
    print("2. Retrieving OTP from response...")
    data = resp.json()
    otp = data.get("debug_otp")
    
    if not otp:
        print("   ❌ Could not find OTP in response!")
        return
        
    print(f"   Found OTP: {otp}")
    
    # 4. Verify OTP
    print("3. Verifying OTP...")
    verify_resp = requests.post(f"{BASE_URL}/auth/otp/verify", json={"email": EMAIL, "otp": otp})
    print(f"   Status: {verify_resp.status_code}")
    print(f"   Response: {verify_resp.json()}")
    
    if verify_resp.status_code == 200 and verify_resp.json().get("success"):
        print("   ✅ SUCCESS: OTP Verified!")
    else:
        print("   ❌ FAILURE: Verification failed.")

if __name__ == "__main__":
    if os.path.exists(DEBUG_LOG):
        # Optional: clear log to avoid confusion? No, just append.
        pass
    test_api_flow()
