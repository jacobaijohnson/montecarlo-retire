"use client";

/**
 * Auth Error Boundary
 *
 * Catches errors within auth routes (login, register, forgot-password, etc.).
 */

export default function AuthError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex items-center justify-center min-h-screen bg-gray-950 text-white">
      <div className="text-center max-w-md mx-auto p-8">
        <div className="text-5xl mb-4">⚠</div>
        <h2 className="text-xl font-bold mb-2">Authentication Error</h2>
        <p className="text-gray-400 mb-4 text-sm">
          {error.message || "An error occurred during authentication."}
        </p>
        <div className="flex gap-3 justify-center">
          <button
            onClick={reset}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors text-sm"
          >
            Try again
          </button>
          <a
            href="/login"
            className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg transition-colors text-sm"
          >
            Back to Login
          </a>
        </div>
      </div>
    </div>
  );
}
