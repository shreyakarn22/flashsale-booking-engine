import QRCode from "qrcode";

export interface QrMatrix {
  size: number;
  /** Row-major, size * size, true = dark module. */
  dark: boolean[];
}

export function qrMatrix(payload: string): QrMatrix {
  const { modules } = QRCode.create(payload, { errorCorrectionLevel: "M" });
  return { size: modules.size, dark: Array.from(modules.data, (v) => v === 1) };
}
