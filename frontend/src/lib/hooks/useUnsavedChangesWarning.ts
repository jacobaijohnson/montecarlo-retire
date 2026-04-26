import { useEffect } from "react";

/**
 * Shows a browser "Leave site?" dialog when the form is dirty.
 * Works for tab close, browser back, and hard navigation.
 */
export function useUnsavedChangesWarning(isDirty: boolean) {
  useEffect(() => {
    if (!isDirty) return;

    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      // Modern browsers show their own generic message; setting returnValue
      // is required for the event to be treated as cancellable.
      e.returnValue = "";
    };

    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [isDirty]);
}
