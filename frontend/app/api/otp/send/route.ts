import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * Proxy OTP send request to the backend API.
 * The backend handles OTP generation, storage (file-based), and email sending.
 */
export async function POST(request: NextRequest) {
  try {
    const body = await request.json();

    let response: Response;
    try {
      response = await fetch(`${API_URL}/auth/otp/send`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
    } catch (fetchError: any) {
      console.error('❌ Cannot reach backend:', fetchError.message);
      return NextResponse.json(
        { success: false, message: 'Cannot connect to backend server. Please ensure the backend is running.' },
        { status: 503 }
      );
    }

    // Parse response safely
    let data: any;
    const responseText = await response.text();
    try {
      data = JSON.parse(responseText);
    } catch {
      console.error('❌ Backend returned non-JSON:', responseText.substring(0, 200));
      return NextResponse.json(
        { success: false, message: 'Backend returned an invalid response' },
        { status: 502 }
      );
    }

    // Normalize backend HTTPException format
    if (!response.ok) {
      return NextResponse.json(
        { success: false, message: data.detail || data.message || 'Failed to send OTP' },
        { status: response.status }
      );
    }

    return NextResponse.json(data, { status: response.status });
  } catch (error: any) {
    console.error('❌ Proxy OTP send error:', error);
    return NextResponse.json(
      { success: false, message: error.message || 'Failed to send OTP' },
      { status: 500 }
    );
  }
}
