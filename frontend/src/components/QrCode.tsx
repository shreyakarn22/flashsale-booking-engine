import { useMemo } from "react";
import { qrMatrix } from "@/lib/qr";

/** A real QR code of `payload`, drawn as SVG on a light panel so it scans. */
export function QrCode({ payload, size = 176 }: { payload: string; size?: number }) {
  const { size: n, dark } = useMemo(() => qrMatrix(payload), [payload]);
  const quiet = 2; // modules of light border around the code
  const path = useMemo(() => {
    let d = "";
    for (let y = 0; y < n; y++) {
      for (let x = 0; x < n; x++) {
        if (dark[y * n + x]) d += `M${x + quiet} ${y + quiet}h1v1h-1z`;
      }
    }
    return d;
  }, [n, dark]);
  const total = n + quiet * 2;
  return (
    <div className="rounded-2xl bg-white p-3">
      <svg
        role="img"
        aria-label="Ticket QR code"
        viewBox={`0 0 ${total} ${total}`}
        width={size}
        height={size}
        shapeRendering="crispEdges"
      >
        <rect width={total} height={total} fill="#ffffff" />
        <path d={path} fill="#0f1115" />
      </svg>
    </div>
  );
}
