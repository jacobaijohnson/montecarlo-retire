/**
 * Tests for useUnsavedChangesWarning hook.
 */

import { renderHook } from "@testing-library/react";
import { useUnsavedChangesWarning } from "@/lib/hooks/useUnsavedChangesWarning";

describe("useUnsavedChangesWarning", () => {
  let addEventListenerSpy: jest.SpyInstance;
  let removeEventListenerSpy: jest.SpyInstance;

  beforeEach(() => {
    addEventListenerSpy = jest.spyOn(window, "addEventListener");
    removeEventListenerSpy = jest.spyOn(window, "removeEventListener");
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  test("does not add listener when isDirty is false", () => {
    renderHook(() => useUnsavedChangesWarning(false));
    const calls = addEventListenerSpy.mock.calls.filter(
      ([event]) => event === "beforeunload"
    );
    expect(calls).toHaveLength(0);
  });

  test("adds beforeunload listener when isDirty is true", () => {
    renderHook(() => useUnsavedChangesWarning(true));
    const calls = addEventListenerSpy.mock.calls.filter(
      ([event]) => event === "beforeunload"
    );
    expect(calls).toHaveLength(1);
  });

  test("removes beforeunload listener on unmount", () => {
    const { unmount } = renderHook(() => useUnsavedChangesWarning(true));
    unmount();
    const calls = removeEventListenerSpy.mock.calls.filter(
      ([event]) => event === "beforeunload"
    );
    expect(calls).toHaveLength(1);
  });

  test("removes listener when isDirty transitions to false", () => {
    const { rerender } = renderHook(
      ({ dirty }: { dirty: boolean }) => useUnsavedChangesWarning(dirty),
      { initialProps: { dirty: true } }
    );
    rerender({ dirty: false });
    const removeCalls = removeEventListenerSpy.mock.calls.filter(
      ([event]) => event === "beforeunload"
    );
    // Cleanup from the truthy effect fires when it re-runs with false
    expect(removeCalls.length).toBeGreaterThanOrEqual(1);
  });

  test("beforeunload handler calls preventDefault and sets returnValue", () => {
    renderHook(() => useUnsavedChangesWarning(true));
    const [[, handler]] = addEventListenerSpy.mock.calls.filter(
      ([event]) => event === "beforeunload"
    );
    const mockEvent = { preventDefault: jest.fn(), returnValue: "" } as unknown as BeforeUnloadEvent;
    handler(mockEvent);
    expect(mockEvent.preventDefault).toHaveBeenCalled();
    expect(mockEvent.returnValue).toBe("");
  });
});
