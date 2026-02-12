import { NextResponse } from 'next/server';

/**
 * Debug endpoint - OTP store has been moved to the backend.
 * This route is kept as a placeholder to avoid 404s but no longer exposes OTP data.
 */
export async function GET() {
  return NextResponse.json({
    message: 'OTP store has been moved to the backend. Check backend logs for OTP debugging.',
    info: 'Use the backend API directly for OTP operations.',
  });
}
