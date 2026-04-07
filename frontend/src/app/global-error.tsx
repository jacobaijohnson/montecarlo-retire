"use client";

/**
 * Global Error Boundary
 *
 * Catches unhandled errors in the root layout.
 * This is the last line of defense — it renders its own <html> and <body>
 * because the root layout may have been the source of the error.
 */

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en" className="dark">
      <body className="bg-gray-950 text-white flex items-center justify-center min-h-screen">
        <div className="text-center max-w-md mx-auto p-8">
          <div className="text-6xl mb-4">⚠</div>
          <h1 className="text-2xl font-bold mb-2">Something went wrong</h1>
          <p className="text-gray-400 mb-6">
            An unexpected error occurred. This has been logged for review.
          </p>
          {error.digest && (
            <p className="text-xs text-gray-600 mb-4 font-mono">
              Error ID: {error.digest}
            </p>
          )}
          <button
            onClick={reset}
            className="px-6 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
          >
            Try again
          </button>
        </div>
      </body>
    </html>
  );
}
