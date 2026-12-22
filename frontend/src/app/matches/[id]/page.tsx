import { Suspense } from "react";
import { Header } from "@/components/Header";
import { MatchPage, MatchSkeleton } from "@/components/MatchPage";
import { NotFoundState } from "@/components/states";

// With Cache Components, reading params must sit inside a Suspense boundary.
export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <>
      <Header back={{ href: "/", label: "All matches" }} />
      <Suspense fallback={<MatchSkeleton />}>
        <MatchRoute params={params} />
      </Suspense>
    </>
  );
}

async function MatchRoute({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const n = Number(id);
  if (!Number.isInteger(n) || n < 1) {
    return (
      <div className="mx-auto max-w-[1240px] px-6 py-16">
        <NotFoundState />
      </div>
    );
  }
  return <MatchPage id={n} />;
}
