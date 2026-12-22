import { Header } from "@/components/Header";
import { NotFoundState } from "@/components/states";

export default function NotFound() {
  return (
    <>
      <Header back={{ href: "/", label: "All matches" }} />
      <div className="mx-auto max-w-[1240px] px-6 py-16">
        <NotFoundState />
      </div>
    </>
  );
}
