import { Suspense } from "react";
import { BookingPage, BookingSkeleton } from "@/components/BookingPage";
import { Header } from "@/components/Header";
import { NotFoundState } from "@/components/states";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <>
      <Header back={{ href: "/", label: "All matches" }} step={2} />
      <Suspense fallback={<BookingSkeleton />}>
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
  return <BookingPage id={n} />;
}
