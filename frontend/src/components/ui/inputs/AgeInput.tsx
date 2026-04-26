"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

const DEFAULT_MARKS = [62, 65, 67, 70];

export interface AgeInputProps {
  value: number | undefined;
  onChange: (v: number | undefined) => void;
  min?: number;
  max?: number;
  marks?: number[];
  id?: string;
  label?: string;
  helperText?: string;
  error?: string;
  className?: string;
  disabled?: boolean;
}

export function AgeInput({
  value,
  onChange,
  min = 18,
  max = 100,
  marks = DEFAULT_MARKS,
  id,
  label,
  helperText,
  error,
  className,
  disabled,
}: AgeInputProps) {
  const inputId = id ?? React.useId();
  const sliderId = `${inputId}-slider`;

  const visibleMarks = marks.filter((m) => m >= min && m <= max);

  const handleSlider = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = parseInt(e.target.value, 10);
    if (!isNaN(v)) onChange(v);
  };

  const handleNumeric = (e: React.ChangeEvent<HTMLInputElement>) => {
    const raw = e.target.value;
    if (raw === "") {
      onChange(undefined);
      return;
    }
    const v = parseInt(raw, 10);
    if (isNaN(v)) return;
    const clamped = v < min ? min : v > max ? max : v;
    onChange(clamped);
  };

  return (
    <div className={cn("space-y-2", className)}>
      {label && (
        <label
          htmlFor={inputId}
          className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
        >
          {label}
        </label>
      )}

      {/* Slider */}
      <div className="space-y-1">
        <input
          id={sliderId}
          type="range"
          min={min}
          max={max}
          step={1}
          value={value ?? min}
          onChange={handleSlider}
          disabled={disabled}
          className="w-full accent-primary"
          aria-label={label ? `${label} slider` : "Age slider"}
          aria-valuenow={value}
          aria-valuemin={min}
          aria-valuemax={max}
        />
        {/* Marks */}
        {visibleMarks.length > 0 && (
          <div className="relative flex justify-between px-0.5">
            {visibleMarks.map((mark) => {
              const pct = ((mark - min) / (max - min)) * 100;
              return (
                <button
                  key={mark}
                  type="button"
                  disabled={disabled}
                  onClick={() => onChange(mark)}
                  style={{ left: `${pct}%` }}
                  className="absolute -translate-x-1/2 text-xs text-muted-foreground hover:text-foreground transition-colors"
                  aria-label={`Set age to ${mark}`}
                >
                  {mark}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Numeric input */}
      <div className="flex items-center gap-2">
        <input
          id={inputId}
          type="number"
          min={min}
          max={max}
          step={1}
          value={value ?? ""}
          onChange={handleNumeric}
          disabled={disabled}
          inputMode="numeric"
          className={cn(
            "flex h-10 w-24 rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background",
            "placeholder:text-muted-foreground",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
            "disabled:cursor-not-allowed disabled:opacity-50",
            error && "border-destructive focus-visible:ring-destructive"
          )}
          aria-label={label ?? "Age"}
        />
        <span className="text-sm text-muted-foreground">years old</span>
      </div>

      {helperText && !error && (
        <p className="text-xs text-muted-foreground">{helperText}</p>
      )}
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
