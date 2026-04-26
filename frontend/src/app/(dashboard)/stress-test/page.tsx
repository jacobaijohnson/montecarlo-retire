"use client";

import { useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";

export default function StressTestRedirectPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const scenarioId = searchParams.get("scenario");

  useEffect(() => {
    if (scenarioId) {
      router.replace(`/scenarios/${scenarioId}/stress-test`);
    }
  }, [scenarioId, router]);

  if (scenarioId) return null;

  return (
    <div className="flex flex-col items-center justify-center h-64 gap-4 text-center">
      <p className="text-muted-foreground">
        Stress Test is now part of the scenario workspace.
      </p>
      <Link
        href="/scenarios"
        className="text-primary underline-offset-4 hover:underline text-sm font-medium"
      >
        Pick a scenario from the list
      </Link>
    </div>
  );
}
