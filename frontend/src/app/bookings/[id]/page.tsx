import { Suspense } from "react";
import { Header } from "@/components/Header";
import { Skeleton } from "@/components/states";
import { TicketScreen } from "@/components/TicketScreen";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <>
      <Header back={{ href: "/", label: "All matches" }} step={4} />
      <Suspense fallback={<Skeleton className="mx-auto mt-10 h-[520px] max-w-[760px]" />}>
        <Route params={params} />
      </Suspense>
    </>
  );
}

async function Route({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <TicketScreen id={id} />;
}
