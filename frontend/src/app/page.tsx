"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/lib/store/auth-store";

export default function Home() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    async function init() {
      // Check if first-boot setup is needed
      try {
        const res = await fetch("/api/setup/status");
        const data = await res.json();
        if (data.setupRequired) {
          router.replace("/setup");
          return;
        }
      } catch {
        // If check fails, fall through to normal routing
      }

      if (isAuthenticated) {
        router.replace("/scenarios");
      } else {
        router.replace("/login");
      }
      setChecked(true);
    }
    init();
  }, [isAuthenticated, router]);

  if (checked) return null;

  return (
    <div className="flex h-screen items-center justify-center">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
    </div>
  );
}
