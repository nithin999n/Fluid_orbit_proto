const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

/**
 * Safe JSON parser — handles non-JSON error responses gracefully.
 */
async function safeJson(response: Response): Promise<any> {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    // Backend returned non-JSON (e.g. plain text "Internal Server Error")
    return { success: false, message: text || `Server error (${response.status})` };
  }
}

/**
 * Normalize backend response to { success, message } format.
 * FastAPI HTTPException returns { detail: "..." } instead of { success, message }.
 */
function normalizeResponse(data: any, responseOk: boolean): { success: boolean; message: string } {
  if (data.success !== undefined) {
    return { success: data.success, message: data.message || '' };
  }
  // FastAPI HTTPException format: { detail: "..." }
  if (data.detail) {
    return { success: false, message: data.detail };
  }
  // Fallback
  return { success: responseOk, message: data.message || (responseOk ? 'OK' : 'Request failed') };
}

/**
 * Send OTP via Backend API
 */
export async function sendOTP(email: string, username?: string): Promise<{ success: boolean; message: string }> {
  try {
    const response = await fetch(`${API_URL}/auth/otp/send`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, username }),
    });

    const data = await safeJson(response);
    return normalizeResponse(data, response.ok);
  } catch (error: any) {
    console.error('Send OTP error:', error);
    return {
      success: false,
      message: error.message || 'Failed to send OTP. Is the backend running?',
    };
  }
}

/**
 * Verify OTP via Backend API
 */
export async function verifyOTP(email: string, otp: string, skipDelete: boolean = false): Promise<{ success: boolean; message: string }> {
  try {
    const response = await fetch(`${API_URL}/auth/otp/verify`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, otp, skip_delete: skipDelete }),
    });

    const data = await safeJson(response);
    return normalizeResponse(data, response.ok);
  } catch (error: any) {
    console.error('Verify OTP error:', error);
    return {
      success: false,
      message: error.message || 'Verification failed. Is the backend running?',
    };
  }
}
