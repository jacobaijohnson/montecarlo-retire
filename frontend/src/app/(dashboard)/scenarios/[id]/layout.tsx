"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { cn } from "@/lib/utils";
import { ChevronRight } from "lucide-react";

const WORKSPACE_TABS = [
  { label: "Overview", slug: "overview" },
  { label: "Inputs", slug: "inputs" },
  { label: "Simulation", slug: "simulate" },
  { label: "Stress Test", slug: "stress-test" },
  { label: "Analytics", slug: "analytics" },
  { label: "Compare", slug: "compare" },
  { label: "Advisor", slug: "advisor" },
  { label: "Report", slug: "report" },
] as const;

function activeSlug(pathname: string, id: string): string {
  // pathname like /scenarios/abc123/overview
  const base = `/scenarios/${id}/`;
  const after = pathname.startsWith(base) ? pathname.slice(base.length) : "";
  // strip trailing segments
  const first = after.split("/")[0];
  return first || "overview";
}

export default function ScenarioWorkspaceLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const params = useParams();
  const pathname = usePathname();
  const id = params.id as string;
  const { data: scenario } = useScenario(id);

  const current = activeSlug(pathname, id);
  const currentTab =
    WORKSPACE_TABS.find((t) => t.slug === current)?.label ?? "Overview";

  return (
    <div className="flex flex-col gap-0 -m-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-1.5 px-6 pt-5 pb-2 text-sm text-muted-foreground">
        <Link href="/scenarios" className="hover:text-foreground transition-colors">
          Scenarios
        </Link>
        <ChevronRight className="h-3.5 w-3.5" />
        <span className="text-foreground font-medium truncate max-w-[180px]">
          {scenario?.name ?? id}
        </span>
        <ChevronRight className="h-3.5 w-3.5" />
        <span>{currentTab}</span>
      </div>

      {/* Sub-tabs strip */}
      <div className="flex gap-0 border-b px-6 overflow-x-auto">
        {WORKSPACE_TABS.map((tab) => {
          const isActive = current === tab.slug;
          return (
            <Link
              key={tab.slug}
              href={`/scenarios/${id}/${tab.slug}`}
              className={cn(
                "shrink-0 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors",
                isActive
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground hover:border-border"
              )}
            >
              {tab.label}
            </Link>
          );
        })}
      </div>

      {/* Page content */}
      <div className="flex-1 p-6">{children}</div>
    </div>
  );
}
