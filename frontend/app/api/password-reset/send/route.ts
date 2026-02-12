import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * Proxy password reset send request to the backend OTP API.
 * The backend generates, stores, and emails the OTP code for password reset.
 */
export async function POST(request: NextRequest) {
  try {
    const { email, username } = await request.json();

    if (!email || !email.includes('@')) {
      return NextResponse.json(
        { success: false, message: 'Invalid email address' },
        { status: 400 }
      );
    }

    // Send OTP via backend (it handles email, storage, expiry)
    const response = await fetch(`${API_URL}/auth/otp/send`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, username }),
    });

    const data = await response.json();

    if (response.ok) {
      return NextResponse.json({
        success: true,
        message: 'Password reset code sent successfully. Check your email.',
      });
    }

    return NextResponse.json(
      { success: false, message: data.detail || data.message || 'Failed to send reset code' },
      { status: response.status }
    );
  } catch (error: any) {
    console.error('❌ Send password reset error:', error);
    return NextResponse.json(
      { success: false, message: 'Failed to send password reset email' },
      { status: 500 }
    );
  }
}
