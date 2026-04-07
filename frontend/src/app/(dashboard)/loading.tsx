/**
 * Dashboard Loading State
 *
 * Shown during route transitions within the dashboard.
 * Uses a simple spinner to indicate loading.
 */

export default function DashboardLoading() {
  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <div className="flex flex-col items-center gap-3">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-gray-600 border-t-blue-500" />
        <p className="text-sm text-gray-400">Loading...</p>
      </div>
    </div>
  );
}
