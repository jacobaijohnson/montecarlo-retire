import { Skeleton } from "@/components/ui/skeleton";

export default function InputsLoading() {
  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <Skeleton className="h-8 w-24" />
          <Skeleton className="h-4 w-40" />
        </div>
        <Skeleton className="h-9 w-28" />
      </div>
      <div className="flex gap-0 border-b pb-0">
        <Skeleton className="h-9 w-20 mr-2" />
        <Skeleton className="h-9 w-36 mr-2" />
        <Skeleton className="h-9 w-28" />
      </div>
      <div className="rounded-lg border p-5 space-y-4">
        <Skeleton className="h-5 w-32" />
        <div className="grid gap-4 md:grid-cols-2">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="space-y-1.5">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-10 w-full" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
