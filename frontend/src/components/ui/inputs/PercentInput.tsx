"use client";

import * as React from "react";
import { NumericFormat } from "react-number-format";
import { cn } from "@/lib/utils";

export interface PercentInputProps {
  /** Stored as a decimal: 0.07 = 7% */
  value: number | undefined;
  onChange: (v: number | undefined) => void;
  min?: number;
  max?: number;
  step?: number;
  displayDecimals?: number;
  showSlider?: boolean;
  id?: string;
  label?: string;
  helperText?: string;
  error?: string;
  className?: string;
  disabled?: boolean;
}

export function PercentInput({
  value,
  onChange,
  min = 0,
  max = 1,
  step = 0.001,
  displayDecimals = 1,
  showSlider = false,
  id,
  label,
  helperText,
  error,
  className,
  disabled,
}: PercentInputProps) {
  const inputId = id ?? React.useId();
  // Display value is the decimal * 100 (e.g. 0.07 → 7.0)
  const displayValue = value !== undefined ? value * 100 : "";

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
      <div className="relative">
        <NumericFormat
          id={inputId}
          value={displayValue}
          onValueChange={({ floatValue }) => {
            if (floatValue === undefined || floatValue === null) {
              onChange(undefined);
            } else {
              const decimal = floatValue / 100;
              const clamped =
                decimal < min ? min : decimal > max ? max : decimal;
              onChange(clamped);
            }
          }}
          decimalScale={displayDecimals}
          allowNegative={false}
          inputMode="decimal"
          suffix="%"
          disabled={disabled}
          className={cn(
            "flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background",
            "placeholder:text-muted-foreground",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
            "disabled:cursor-not-allowed disabled:opacity-50",
            error && "border-destructive focus-visible:ring-destructive"
          )}
          placeholder={`${(min * 100).toFixed(displayDecimals)}%`}
        />
      </div>
      {showSlider && (
        <input
          type="range"
          min={min * 100}
          max={max * 100}
          step={(step * 100).toFixed(3)}
          value={value !== undefined ? value * 100 : min * 100}
          onChange={(e) => {
            const decimal = parseFloat(e.target.value) / 100;
            onChange(decimal);
          }}
          disabled={disabled}
          className="w-full accent-primary"
          aria-label={label ? `${label} slider` : "Percent slider"}
        />
      )}
      {helperText && !error && (
        <p className="text-xs text-muted-foreground">{helperText}</p>
      )}
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
