import { Suspense } from "react";
import { Header } from "@/components/Header";
import { PayPlaceholder } from "@/components/PayPlaceholder";
import { NotFoundState, Skeleton } from "@/components/states";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <>
      <Header back={{ href: "/", label: "All matches" }} step={3} />
      <Suspense fallback={<Skeleton className="mx-auto mt-10 h-[320px] max-w-[900px]" />}>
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
  return <PayPlaceholder id={n} />;
}
