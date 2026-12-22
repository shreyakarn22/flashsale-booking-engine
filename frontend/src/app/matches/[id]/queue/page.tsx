import { Suspense } from "react";
import { Header } from "@/components/Header";
import { Skeleton, NotFoundState } from "@/components/states";
import { WaitingRoom } from "@/components/WaitingRoom";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <>
      <Header back={{ href: "/", label: "All matches" }} step={1} />
      <Suspense fallback={<Skeleton className="mx-auto mt-10 h-[420px] max-w-[620px]" />}>
        <Route params={params} />
      </Suspense>
    </>
  );
}

async function Route({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const n = Number(id);
  if (!Number.isInteger(n) || n < 1) {
    return <div className="mx-auto max-w-[1240px] px-6 py-16"><NotFoundState /></div>;
  }
  return <WaitingRoom id={n} />;
}
