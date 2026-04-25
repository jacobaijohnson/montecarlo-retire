"use client";

import * as React from "react";
import { NumericFormat } from "react-number-format";
import { cn } from "@/lib/utils";

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: "$",
  EUR: "€",
  GBP: "£",
  CAD: "CA$",
  AUD: "A$",
  JPY: "¥",
};

export interface MoneyInputProps {
  value: number | undefined;
  onChange: (v: number | undefined) => void;
  currency?: string;
  min?: number;
  max?: number;
  step?: number;
  id?: string;
  label?: string;
  helperText?: string;
  error?: string;
  className?: string;
  placeholder?: string;
  disabled?: boolean;
}

export function MoneyInput({
  value,
  onChange,
  currency = "USD",
  min,
  max,
  id,
  label,
  helperText,
  error,
  className,
  placeholder = "0",
  disabled,
}: MoneyInputProps) {
  const symbol = CURRENCY_SYMBOLS[currency] ?? currency;
  const inputId = id ?? React.useId();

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
        <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm text-muted-foreground select-none">
          {symbol}
        </span>
        <NumericFormat
          id={inputId}
          value={value ?? ""}
          onValueChange={({ floatValue }) => {
            if (floatValue === undefined || floatValue === null) {
              onChange(undefined);
            } else {
              const clamped =
                min !== undefined && floatValue < min
                  ? min
                  : max !== undefined && floatValue > max
                  ? max
                  : floatValue;
              onChange(clamped);
            }
          }}
          thousandSeparator
          decimalScale={0}
          allowNegative={false}
          inputMode="decimal"
          placeholder={placeholder}
          disabled={disabled}
          className={cn(
            "flex h-10 w-full rounded-md border border-input bg-background pl-7 pr-3 py-2 text-sm ring-offset-background",
            "placeholder:text-muted-foreground",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
            "disabled:cursor-not-allowed disabled:opacity-50",
            error && "border-destructive focus-visible:ring-destructive"
          )}
        />
      </div>
      {helperText && !error && (
        <p className="text-xs text-muted-foreground">{helperText}</p>
      )}
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
