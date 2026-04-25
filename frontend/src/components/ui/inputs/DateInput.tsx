"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export interface DateInputProps {
  value: Date | undefined;
  onChange: (v: Date | undefined) => void;
  minYear?: number;
  maxYear?: number;
  id?: string;
  label?: string;
  helperText?: string;
  error?: string;
  className?: string;
  disabled?: boolean;
}

function toISODateString(d: Date): string {
  // Local-date YYYY-MM-DD (not UTC-shifted)
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function fromISODateString(s: string): Date | undefined {
  if (!s) return undefined;
  const [y, m, d] = s.split("-").map(Number);
  if (!y || !m || !d) return undefined;
  return new Date(y, m - 1, d);
}

export function DateInput({
  value,
  onChange,
  minYear = 1900,
  maxYear,
  id,
  label,
  helperText,
  error,
  className,
  disabled,
}: DateInputProps) {
  const inputId = id ?? React.useId();
  const currentYear = new Date().getFullYear();
  const resolvedMaxYear = maxYear ?? currentYear;

  const minAttr = `${minYear}-01-01`;
  const maxAttr = `${resolvedMaxYear}-12-31`;
  const valueAttr = value ? toISODateString(value) : "";

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const parsed = fromISODateString(e.target.value);
    onChange(parsed);
  };

  return (
    <div className={cn("space-y-1", className)}>
      {label && (
        <label
          htmlFor={inputId}
          className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
        >
          {label}
        </label>
      )}
      <input
        id={inputId}
        type="date"
        min={minAttr}
        max={maxAttr}
        value={valueAttr}
        onChange={handleChange}
        disabled={disabled}
        className={cn(
          "flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background",
          "placeholder:text-muted-foreground",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
          "disabled:cursor-not-allowed disabled:opacity-50",
          error && "border-destructive focus-visible:ring-destructive"
        )}
      />
      {helperText && !error && (
        <p className="text-xs text-muted-foreground">{helperText}</p>
      )}
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
