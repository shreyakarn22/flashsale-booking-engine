"use client";

import type { BlockOut } from "@/api/types";
import { blockAriaLabel, blockFill, isDimmed, priceBands } from "@/lib/blocks";
import { STRIPES, blockShape, floodlights, type VenueLayout } from "@/venues/ipl-bowl";

interface StadiumMapProps {
  layout: VenueLayout;
  blocks: BlockOut[];
  venueName: string;
  priceFilter: number | null;
  hovered: string | null;
  onHover: (blockCode: string | null) => void;
}

/**
 * The stadium bowl. Preview mode only: hover or focus shows block info, and
 * nothing is clickable. Interactive mode arrives with the booking page (D2).
 */
export function StadiumMap({ layout, blocks, venueName, priceFilter, hovered, onHover }: StadiumMapProps) {
  const bands = priceBands(blocks);
  const { x: cx, y: cy } = layout.centre;
  return (
    <svg
      role="group"
      aria-label={`${venueName}: ${blocks.length} blocks in two levels around the ground`}
      viewBox="0 0 720 520"
      className="block h-auto w-full"
    >
      <defs>
        <clipPath id="grass">
          <ellipse cx={cx} cy={cy} rx="195" ry="140" />
        </clipPath>
      </defs>
      <ellipse cx={cx} cy={cy} rx="350" ry="254" fill="#13161C" stroke="#262B36" strokeWidth="2" />
      <ellipse cx={cx} cy={cy} rx="338" ry="245" fill="none" stroke="#1C2029" strokeWidth="6" />
      {floodlights(layout).map((l) => (
        <g key={`${l.x}-${l.y}`}>
          <circle cx={l.x} cy={l.y} r="22" fill="#FFF4D6" opacity="0.1" />
          <circle cx={l.x} cy={l.y} r="5" fill="#FFF4D6" />
        </g>
      ))}
      {blocks.map((b) => {
        const shape = blockShape(layout, b.block_code);
        if (!shape) return null;
        const dimmed = isDimmed(b, priceFilter);
        const selected = hovered === b.block_code;
        const soldOut = b.seats_left === 0;
        const opacity = dimmed ? 0.28 : 1;
        return (
          <g
            key={b.block_code}
            className="blk"
            data-block={b.block_code}
            data-dimmed={dimmed}
            tabIndex={0}
            role="img"
            aria-label={blockAriaLabel(b)}
            onMouseEnter={() => onHover(b.block_code)}
            onMouseLeave={() => onHover(null)}
            onFocus={() => onHover(b.block_code)}
            onBlur={() => onHover(null)}
          >
            <path
              className="fill"
              d={shape.d}
              fill={blockFill(b, bands)}
              opacity={opacity}
              stroke={selected ? "#ECEEF2" : "#0F1115"}
              strokeWidth={selected ? 2.5 : 1.5}
            />
            <path d={shape.rowsD} fill="none" stroke="#0F1115" strokeOpacity="0.28" strokeWidth="1" opacity={opacity} />
            <text
              x={shape.tx}
              y={shape.ty}
              textAnchor="middle"
              dominantBaseline="middle"
              fill={soldOut ? "#7D8494" : "#0F1115"}
              fontSize="11"
              fontWeight="700"
              letterSpacing="0.06em"
              opacity={opacity}
            >
              {shape.label}
            </text>
          </g>
        );
      })}
      <ellipse cx={cx} cy={cy} rx="195" ry="140" fill="#1C4632" />
      <g clipPath="url(#grass)">
        {STRIPES.map((x) => (
          <rect key={x} x={x} y="110" width="15" height="300" fill="#205239" />
        ))}
      </g>
      <ellipse cx={cx} cy={cy} rx="183" ry="130" fill="none" stroke="#DDE6EA" strokeOpacity="0.55" strokeWidth="1.5" />
      <ellipse cx={cx} cy={cy} rx="104" ry="76" fill="none" stroke="#3A7A58" strokeWidth="1.5" strokeDasharray="5 5" />
      <rect x="352" y="226" width="16" height="68" rx="2" fill="#CDB98F" />
      <line x1="349" y1="235" x2="371" y2="235" stroke="#F4EEE0" strokeWidth="1" />
      <line x1="349" y1="285" x2="371" y2="285" stroke="#F4EEE0" strokeWidth="1" />
      <rect x="336" y="123" width="48" height="5" rx="1" fill="#ECEEF2" />
      <rect x="336" y="392" width="48" height="5" rx="1" fill="#ECEEF2" />
    </svg>
  );
}
