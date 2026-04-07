"use client";

import { cn } from "@/lib/utils";

interface SuccessGaugeProps {
  rate: number;
  size?: number;
}

export function SuccessGauge({ rate, size = 180 }: SuccessGaugeProps) {
  const percentage = Math.round(rate * 100);
  const circumference = 2 * Math.PI * 70;
  const strokeDashoffset = circumference - (rate * circumference * 0.75);
  const rotation = -135;

  const color =
    rate >= 0.8
      ? "text-green-500"
      : rate >= 0.6
      ? "text-yellow-500"
      : "text-red-500";

  const bgColor =
    rate >= 0.8
      ? "text-green-500/20"
      : rate >= 0.6
      ? "text-yellow-500/20"
      : "text-red-500/20";

  return (
    <div
      className="relative flex items-center justify-center"
      style={{ width: size, height: size }}
      role="meter"
      aria-valuenow={percentage}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={`Success rate: ${percentage}%`}
    >
      <svg
        viewBox="0 0 160 160"
        className="absolute"
        style={{ width: size, height: size }}
      >
        {/* Background arc */}
        <circle
          cx="80"
          cy="80"
          r="70"
          fill="none"
          strokeWidth="12"
          strokeLinecap="round"
          className={cn("stroke-current", bgColor)}
          strokeDasharray={circumference}
          strokeDashoffset={circumference * 0.25}
          transform={`rotate(${rotation} 80 80)`}
        />
        {/* Foreground arc */}
        <circle
          cx="80"
          cy="80"
          r="70"
          fill="none"
          strokeWidth="12"
          strokeLinecap="round"
          className={cn("stroke-current transition-all duration-1000", color)}
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          transform={`rotate(${rotation} 80 80)`}
        />
      </svg>
      <div className="text-center">
        <span className={cn("text-3xl font-bold", color)}>{percentage}%</span>
        <p className="text-xs text-muted-foreground">Success Rate</p>
      </div>
    </div>
  );
}
