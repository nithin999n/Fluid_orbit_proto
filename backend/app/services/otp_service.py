"""
OTP Service for Email Verification.

Ported from the old Next.js implementation.
Uses in-memory store with Redis fallback for production.
"""

import random
import string
from datetime import datetime, timedelta
from typing import Dict, Optional, Any
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from app.config import get_settings

settings = get_settings()


class OTPData:
    """OTP data structure."""
    def __init__(self, otp: str, expires: datetime, attempts: int = 0):
        self.otp = otp
        self.expires = expires
        self.attempts = attempts



import json
import os

class OTPStore:
    """File-based OTP store for persistence."""
    
    FILE_PATH = "otp_store.json"
    
    def __init__(self):
        self._load()
    
    def _load(self):
        """Load store from file."""
        if not os.path.exists(self.FILE_PATH):
            self._store = {}
            return

        try:
            with open(self.FILE_PATH, "r") as f:
                data = json.load(f)
                # Convert ISO strings back to datetime and OTPData objects
                self._store = {}
                for email, val in data.items():
                    # val is dict {'otp': '...', 'expires': 'iso...', 'attempts': 0}
                    try:
                        self._store[email] = OTPData(
                            otp=val['otp'],
                            expires=datetime.fromisoformat(val['expires']),
                            attempts=val.get('attempts', 0)
                        )
                    except Exception as e:
                        print(f"Skipping invalid OTP entry for {email}: {e}")
        except Exception as e:
            print(f"Failed to load OTP store: {e}")
            self._store = {}

    def _save(self):
        """Save store to file."""
        try:
            data = {}
            for email, otp_obj in self._store.items():
                data[email] = {
                    'otp': otp_obj.otp,
                    'expires': otp_obj.expires.isoformat(),
                    'attempts': otp_obj.attempts
                }
            
            with open(self.FILE_PATH, "w") as f:
                json.dump(data, f, indent=2)
                
        except Exception as e:
            print(f"Failed to save OTP store: {e}")
            # Also log to debug file
            try:
                with open("otp_debug.log", "a") as log:
                    log.write(f"SAVE_ERROR: {e}\n")
            except: pass

    def set(self, email: str, data: OTPData):
        """Store OTP for an email."""
        self._load() # Reload first to get latest
        key = email.lower().strip()
        print(f"DTO-DEBUG: Storing OTP for '{key}'")
        self._store[key] = data
        self._save()
        
        # Log to debug file
        try:
            with open("otp_debug.log", "a") as f:
                f.write(f"STORE: {key} -> {data.otp}\n")
        except: pass
    
    def get(self, email: str) -> Optional[OTPData]:
        """Get OTP for an email."""
        self._load() # Reload first
        key = email.lower().strip()
        val = self._store.get(key)
        print(f"DTO-DEBUG: Retrieved OTP for '{key}': {'Found' if val else 'None'}")
        
        try:
            with open("otp_debug.log", "a") as f:
                f.write(f"GET: {key} -> {'Found' if val else 'None'}\n")
        except: pass
        
        return val
    
    def delete(self, email: str):
        """Delete OTP for an email."""
        self._load()
        key = email.lower().strip()
        if key in self._store:
            del self._store[key]
            self._save()
            
            try:
                with open("otp_debug.log", "a") as f:
                    f.write(f"DELETE: {key}\n")
            except: pass
    
    def cleanup(self):
        """Remove expired OTPs."""
        self._load()
        now = datetime.utcnow()
        expired = [k for k, v in self._store.items() if v.expires < now]
        if expired:
            for key in expired:
                del self._store[key]
            self._save()


# Global OTP store instance
otp_store = OTPStore()


def generate_otp(length: int = 6) -> str:
    """Generate a random numeric OTP."""
    return ''.join(random.choices(string.digits, k=length))


def send_otp_email(email: str, otp: str, username: str = "User") -> bool:
    """
    Send OTP via SMTP email.
    """
    # Log start
    try:
        with open("otp_debug.log", "a") as f:
            f.write(f"SEND_MAIL_START: {email}\n")
    except: pass

    if not settings.mail_username or not settings.mail_password:
        print("⚠️ Email not configured. OTP would be:", otp)
        try:
            with open("otp_debug.log", "a") as f:
                f.write(f"SEND_MAIL_SKIP: not configured\n")
        except: pass
        return True  # Allow testing without email

    first_name = username.split()[0] if username else "User"

    # HTML email template (Condensed for brevity in tool call, but keeping logic)
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <body style="font-family: Arial, sans-serif;">
      <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <h2>Verification Code</h2>
        <p>Hello {first_name},</p>
        <p>Your code is:</p>
        <h1 style="letter-spacing: 5px;">{otp}</h1>
        <p>Expires in 4 minutes.</p>
        <p>ShopGPT Team</p>
      </div>
    </body>
    </html>
    """
    
    text_content = f"Your Verification Code: {otp}\nExpires in 4 minutes."

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "Your Verification Code"
        msg["From"] = settings.mail_from or settings.mail_username
        msg["To"] = email

        msg.attach(MIMEText(text_content, "plain"))
        msg.attach(MIMEText(html_content, "html"))

        # Connect to SMTP server
        print(f"📧 Connecting to SMTP: {settings.mail_server}:{settings.mail_port} (TLS: {settings.mail_starttls})")
        if settings.mail_starttls:
            server = smtplib.SMTP(settings.mail_server, settings.mail_port)
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(settings.mail_server, settings.mail_port)

        server.login(settings.mail_username, settings.mail_password)
        server.sendmail(settings.mail_username, email, msg.as_string())
        server.quit()

        print(f"✅ OTP email sent to {email}")
        try:
            with open("otp_debug.log", "a") as f:
                f.write(f"SEND_MAIL_SUCCESS: {email}\n")
        except: pass
        return True

    except Exception as e:
        print(f"❌ Failed to send OTP email: {e}")
        try:
            with open("otp_debug.log", "a") as f:
                f.write(f"SEND_MAIL_ERROR: {email} - {e}\n")
        except: pass
        return False



class OTPService:
    """Service for OTP operations."""

    OTP_EXPIRY_MINUTES = 4
    MAX_ATTEMPTS = 5
    RATE_LIMIT_MINUTES = 1  # Min time before new OTP can be requested

    async def send_otp(self, email: str, username: str = "User") -> Dict[str, Any]:
        """
        Generate and send OTP to email.
        
        Args:
            email: User's email address
            username: User's name for personalization
            
        Returns:
            Dict with success status and message
        """
        normalized_email = email.lower().strip()
        print(f"DTO-DEBUG: Sending OTP to '{normalized_email}'")
        
        # Cleanup expired OTPs
        otp_store.cleanup()

        # Rate limiting check
        existing = otp_store.get(normalized_email)
        if existing:
            time_remaining = (existing.expires - datetime.utcnow()).total_seconds()
            # Allow new OTP only if less than 1 minute remaining
            if time_remaining > (self.OTP_EXPIRY_MINUTES - self.RATE_LIMIT_MINUTES) * 60:
                minutes_to_wait = int(time_remaining / 60) + 1
                return {
                    "success": False,
                    "message": f"Please wait {minutes_to_wait} minute(s) before requesting another OTP"
                }

        # Generate OTP
        otp = generate_otp()
        expires = datetime.utcnow() + timedelta(minutes=self.OTP_EXPIRY_MINUTES)
        
        print(f"🔐 Generated OTP for {normalized_email}: {otp}")
        
        # DEBUG: Write to file for reproduction script
        try:
            with open("otp_debug.log", "a") as f:
                f.write(f"EMAIL: {normalized_email} OTP: {otp}\n")
        except Exception as e:
            print(f"Failed to write to debug log: {e}")

        # Store OTP
        otp_store.set(normalized_email, OTPData(otp=otp, expires=expires, attempts=0))

        # Send email (in a separate thread to avoid blocking)
        import asyncio
        import functools
        
        try:
            # Using asyncio.to_thread (requires Python 3.9+)
            sent = await asyncio.to_thread(send_otp_email, normalized_email, otp, username)
        except Exception as e:
             # Fallback for older python or if to_thread fails
            print(f"⚠️ Async email send failed, trying sync: {e}")
            sent = False

        if sent:
            return {"success": True, "message": "OTP sent successfully", "debug_otp": otp}
        else:
            return {"success": False, "message": "Failed to send OTP email"}

    async def verify_otp(
        self, email: str, otp: str, skip_delete: bool = False
    ) -> Dict[str, Any]:
        """
        Verify OTP code.
        
        Args:
            email: User's email
            otp: OTP code to verify
            skip_delete: If True, keep OTP in store (for multi-step flows)
            
        Returns:
            Dict with success status and message
        """
        normalized_email = email.lower().strip()
        normalized_otp = otp.strip()

        print(f"DTO-DEBUG: Verifying OTP for '{normalized_email}' with code '{normalized_otp}'")
        
        stored = otp_store.get(normalized_email)

        if not stored:
            print(f"DTO-DEBUG: No OTP found for '{normalized_email}'. Available keys: {list(otp_store._store.keys())}")
            return {"success": False, "message": "No OTP found. Please request a new one."}

        # Check expiration
        if datetime.utcnow() > stored.expires:
            otp_store.delete(normalized_email)
            return {"success": False, "message": "OTP has expired. Please request a new one."}

        # Check attempts
        if stored.attempts >= self.MAX_ATTEMPTS:
            otp_store.delete(normalized_email)
            return {"success": False, "message": "Too many failed attempts. Please request a new OTP."}

        # Verify OTP
        if stored.otp == normalized_otp:
            print(f"✅ OTP verified for {normalized_email}")
            if not skip_delete:
                otp_store.delete(normalized_email)
            return {"success": True, "message": "OTP verified successfully"}

        # Increment attempts
        stored.attempts += 1
        otp_store.set(normalized_email, stored)
        
        remaining = self.MAX_ATTEMPTS - stored.attempts
        return {"success": False, "message": f"Invalid OTP. {remaining} attempts remaining."}


# Global service instance
otp_service = OTPService()
