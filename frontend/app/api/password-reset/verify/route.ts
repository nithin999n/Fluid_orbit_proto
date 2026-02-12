import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * Proxy password reset verify request to the backend OTP API.
 * The backend verifies the OTP code from its persistent file-based store.
 */
export async function POST(request: NextRequest) {
  try {
    const { email, token } = await request.json();

    if (!email || !token) {
      return NextResponse.json(
        { success: false, message: 'Email and verification code are required' },
        { status: 400 }
      );
    }

    // Verify OTP via backend (token is the OTP code for password reset)
    const response = await fetch(`${API_URL}/auth/otp/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: email.trim().toLowerCase(),
        otp: token,
        skip_delete: false,
      }),
    });

    const data = await response.json();

    // Backend returns error in `detail` field for HTTPException
    if (!response.ok) {
      return NextResponse.json(
        { success: false, message: data.detail || data.message || 'Invalid or expired reset code' },
        { status: response.status }
      );
    }

    return NextResponse.json({
      success: true,
      message: 'Verification code verified successfully',
    });
  } catch (error: any) {
    console.error('❌ Verify reset token error:', error);
    return NextResponse.json(
      { success: false, message: 'Verification failed' },
      { status: 500 }
    );
  }
}
