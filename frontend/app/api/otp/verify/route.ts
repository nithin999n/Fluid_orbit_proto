import { NextRequest, NextResponse } from 'next/server';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * Proxy OTP verify request to the backend API.
 * Handles error responses gracefully so the frontend always gets valid JSON.
 */
export async function POST(request: NextRequest) {
  try {
    const body = await request.json();

    // Map frontend field names to backend field names
    const backendBody: any = {
      email: body.email,
      otp: body.otp,
    };

    // Handle skipDelete -> skip_delete mapping
    if (body.skipDelete !== undefined) {
      backendBody.skip_delete = body.skipDelete;
    }
    if (body.skip_delete !== undefined) {
      backendBody.skip_delete = body.skip_delete;
    }

    let response: Response;
    try {
      response = await fetch(`${API_URL}/auth/otp/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(backendBody),
      });
    } catch (fetchError: any) {
      // Backend is unreachable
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

    // Normalize backend HTTPException format { detail: "..." } → { success, message }
    if (!response.ok) {
      return NextResponse.json(
        { success: false, message: data.detail || data.message || 'Verification failed' },
        { status: response.status }
      );
    }

    return NextResponse.json(data, { status: response.status });
  } catch (error: any) {
    console.error('❌ Proxy OTP verify error:', error);
    return NextResponse.json(
      { success: false, message: error.message || 'Verification failed' },
      { status: 500 }
    );
  }
}
