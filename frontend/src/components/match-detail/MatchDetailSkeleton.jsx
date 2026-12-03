import Skeleton from '../common/Skeleton';

export default function MatchDetailSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12" role="status" aria-label="Maç detayları yükleniyor">
      <div className="space-y-3 lg:col-span-7">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
      <div className="space-y-4 lg:col-span-5">
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-36 w-full" />
      </div>
    </div>
  );
}
