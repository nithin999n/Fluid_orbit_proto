'use client';

import { useState, useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import SignInForm from '../../components/SignInForm';
import SignUpForm from '../../components/SignUpForm';

// Determine API URL
const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

interface SharedMessage {
  role: 'user' | 'ai';
  content: string;
  timestamp?: string;
  products?: any[];
  error?: boolean;
  details?: string;
  clarification?: any;
}

interface SharedData {
  messages: SharedMessage[];
  share_type: 'entire' | 'single';
  preview?: string;
  created_at?: string;
}

export default function SharedPage() {
  const params = useParams();
  const router = useRouter();
  const token = params.token as string;

  const [data, setData] = useState<SharedData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showLoginPopup, setShowLoginPopup] = useState(false);
  const [showLoginModal, setShowLoginModal] = useState(false); // For "Continue Conversation"
  const [timeRemaining, setTimeRemaining] = useState(30);
  const [isSignUp, setIsSignUp] = useState(false);

  // Fetch shared conversation
  useEffect(() => {
    if (!token) return;

    const fetchData = async () => {
      try {
        const res = await fetch(`${API_URL}/share/${token}`);
        if (!res.ok) {
           if (res.status === 404) throw new Error('Shared conversation not found');
           throw new Error('Failed to load conversation');
        }
        const jsonData = await res.json();
        setData(jsonData);
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [token]);

  // 30-second timer for Login Popup
  useEffect(() => {
    if (loading || error) return;

    const timer = setInterval(() => {
      setTimeRemaining((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          setShowLoginPopup(true);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [loading, error]);

  const handleContinue = () => {
    // Check if user is logged in
    const accessToken = localStorage.getItem('access_token');
    if (accessToken) {
      // User is logged in, redirect to home with this conversation
      // We need to pass the messages to the home page. 
      // Option 1: Save to localStorage as a "pending import"
      if (data) {
         localStorage.setItem('pending_share_import', JSON.stringify(data.messages));
         router.push('/');
      }
    } else {
      // User not logged in, show login modal
      setShowLoginModal(true);
    }
  };

  const handleLoginSuccess = () => {
      // After login, save data and redirect
      if (data) {
        localStorage.setItem('pending_share_import', JSON.stringify(data.messages));
        router.push('/');
      }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-black border-t-transparent dark:border-white dark:border-t-transparent"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-gray-50 dark:bg-gray-900 text-center p-4">
        <h1 className="text-2xl font-bold text-red-600 mb-2">Error</h1>
        <p className="text-gray-600 dark:text-gray-400">{error}</p>
        <button 
           onClick={() => router.push('/')}
           className="mt-4 px-4 py-2 bg-black dark:bg-white text-white dark:text-black rounded-lg"
        >
            Go Home
        </button>
      </div>
    );
  }

  return (
    <div className="relative min-h-screen bg-gray-50 dark:bg-gray-900 text-black dark:text-white font-sans transition-colors duration-300">
      
      {/* Header */}
      <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-gray-200 dark:border-gray-800 bg-white/80 dark:bg-gray-900/80 px-4 backdrop-blur-md">
        <div className="flex items-center gap-2">
            <img src="/fluid-orbit-infinity-logo.png" alt="Logo" className="h-8 w-8 object-contain" />
            <span className="font-bold">Fluid Orbit</span>
        </div>
        <button
          onClick={handleContinue}
          className="rounded-full bg-blue-600 px-4 py-1.5 text-sm font-semibold text-white shadow-lg shadow-blue-500/30 transition-transform hover:scale-105 active:scale-95"
        >
          Continue Conversation
        </button>
      </header>

      {/* Content */}
      <main className="mx-auto max-w-3xl p-4 sm:p-6 pb-24">
         <div className="mb-6 text-center">
             <span className="inline-block rounded-full bg-gray-200 dark:bg-gray-800 px-3 py-1 text-xs font-medium text-gray-600 dark:text-gray-300">
                Shared Conversation
             </span>
             {data?.share_type === 'single' && (
                 <p className="mt-2 text-sm text-gray-500">Showing specific message snippet</p>
             )}
         </div>

         <div className="space-y-6">
            {data?.messages.map((msg, i) => (
                <motion.div
                    key={i}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.1 }}
                    className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
                >
                    <div
                        className={`max-w-[85%] rounded-2xl p-4 shadow-sm ${
                            msg.role === 'user'
                                ? 'bg-black text-white dark:bg-white dark:text-black'
                                : 'bg-white text-black dark:bg-gray-800 dark:text-white'
                        }`}
                    >
                        <p className="whitespace-pre-wrap text-sm sm:text-base">{msg.content}</p>
                        
                        {/* Render products if any (simplified view) */}
                        {msg.products && msg.products.length > 0 && (
                            <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
                                {msg.products.slice(0, 4).map((prod: any, idx: number) => (
                                    <div key={idx} className="flex gap-2 rounded-lg bg-gray-50 dark:bg-gray-700 p-2">
                                        <div className="h-12 w-12 flex-shrink-0 overflow-hidden rounded-md bg-white">
                                           <img src={prod.image || prod.image_url} alt="" className="h-full w-full object-contain" />
                                        </div>
                                        <div className="min-w-0 flex-1">
                                            <p className="truncate text-xs font-medium">{prod.title || prod.name}</p>
                                            <p className="text-xs text-gray-500 dark:text-gray-400">{prod.price}</p>
                                        </div>
                                    </div>
                                ))}
                                {msg.products.length > 4 && (
                                    <div className="col-span-1 sm:col-span-2 text-center text-xs text-gray-500">
                                        + {msg.products.length - 4} more products
                                    </div>
                                )}
                            </div>
                        )}
                    </div>
                </motion.div>
            ))}
         </div>
      </main>

      {/* 30-Second Login Popup */}
      <AnimatePresence>
        {showLoginPopup && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4"
          >
             <motion.div
                initial={{ scale: 0.9, y: 20 }}
                animate={{ scale: 1, y: 0 }}
                exit={{ scale: 0.9, y: 20 }}
                className="w-full max-w-sm rounded-2xl bg-white dark:bg-gray-900 p-6 shadow-2xl"
             >
                 <div className="mb-4 text-center">
                     <h2 className="text-xl font-bold">Enjoying the conversation?</h2>
                     <p className="mt-2 text-gray-600 dark:text-gray-400">
                         Create an account to save this chat, generate more results, and personalize your experience.
                     </p>
                 </div>
                 
                 <div className="space-y-3">
                     <button
                        onClick={() => {
                            setShowLoginPopup(false);
                            setShowLoginModal(true);
                        }}
                        className="w-full rounded-xl bg-black dark:bg-white py-3 font-semibold text-white dark:text-black transition-transform active:scale-95"
                     >
                         Log In / Sign Up
                     </button>
                     <button
                        onClick={() => setShowLoginPopup(false)}
                        className="w-full rounded-xl border border-gray-200 dark:border-gray-700 py-3 font-medium hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
                     >
                         Skip for now
                     </button>
                 </div>
             </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
      
      {/* Login Modal (Reuse SignInForm and SignUpForm logic) */}
      <AnimatePresence>
          {showLoginModal && (
              <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
                  <div className="w-full max-w-md bg-white rounded-3xl overflow-hidden relative">
                      <button 
                         onClick={() => setShowLoginModal(false)}
                         className="absolute top-4 right-4 text-gray-500 hover:text-black z-20"
                      >
                          <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
                      </button>
                      
                      <div className="p-8">
                      {isSignUp ? (
                          <SignUpForm 
                             onToggle={() => setIsSignUp(false)}
                             onSubmit={async (email, password) => {
                                try {
                                    const response = await fetch(`${API_URL}/auth/signup`, {
                                        method: 'POST',
                                        headers: { 'Content-Type': 'application/json' },
                                        body: JSON.stringify({ email, password }),
                                    });
                                    
                                    if (!response.ok) throw new Error('Sign up failed');
                                    
                                    const data = await response.json();
                                    localStorage.setItem('access_token', data.access_token);
                                    localStorage.setItem('user_email', email);
                                    
                                    handleLoginSuccess();
                                } catch (e) {
                                    console.error(e);
                                    alert('Sign up failed. Please try again.');
                                }
                             }}
                             onGoogleAuth={() => {
                                window.location.href = `${API_URL}/auth/google/login`;
                             }}
                          />
                      ) : (
                          <SignInForm 
                              onToggle={() => setIsSignUp(true)}
                              onSubmit={async (email, password) => {
                                  try {
                                      const response = await fetch(`${API_URL}/auth/login`, {
                                          method: 'POST',
                                          headers: { 'Content-Type': 'application/json' },
                                          body: JSON.stringify({ email, password }),
                                      });
                                      
                                      if (!response.ok) throw new Error('Login failed');
                                      
                                      const data = await response.json();
                                      localStorage.setItem('access_token', data.access_token);
                                      localStorage.setItem('user_email', email);
                                      
                                      handleLoginSuccess();
                                  } catch (e) {
                                      console.error(e);
                                      alert('Login failed. Please check your credentials.');
                                  }
                              }}
                              onGoogleAuth={() => {
                                  window.location.href = `${API_URL}/auth/google/login`;
                              }}
                          />
                      )}
                      </div>
                  </div>
              </div>
          )}
      </AnimatePresence>

    </div>
  );
}
