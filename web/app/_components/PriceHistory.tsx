"use client";

import { useEffect, useId, useMemo, useState, type KeyboardEvent, type PointerEvent } from "react";

import type { PricePoint } from "@/lib/types";

import { formatDate, formatINR, formatINRShort } from "./format";

type Loaded = { history: PricePoint[]; lastSeen: string };

/** Price history for one listing: a step line (a price holds until it changes) plus a table view. */
export function PriceHistory({ listingId, title }: { listingId: number; title: string }) {
  const [data, setData] = useState<Loaded | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch(`/api/listings/${listingId}/history`)
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(body.error ?? `HTTP ${res.status}`);
        return body as Loaded;
      })
      .then((body) => !cancelled && setData(body))
      .catch((err: Error) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [listingId]);

  if (error) return <p className="text-sm text-red-700 dark:text-red-400">Couldn’t load price history: {error}</p>;
  if (!data) return <p className="text-sm text-[var(--text-secondary)]">Loading price history…</p>;

  const { history, lastSeen } = data;
  if (history.length === 0) return <p className="text-sm text-[var(--text-secondary)]">No price history yet.</p>;
  if (history.length === 1) {
    // One price: nothing to plot, so state it.
    return (
      <div className="text-sm">
        <span className="text-lg font-semibold">{formatINR(history[0].price)}</span>{" "}
        <span className="text-[var(--text-secondary)]">
          since {formatDate(history[0].recorded_at)} · no price changes seen (last checked{" "}
          {formatDate(lastSeen)})
        </span>
      </div>
    );
  }
  return <StepChart history={history} lastSeen={lastSeen} title={title} />;
}

const W = 640;
const H = 220;
const PAD = { top: 16, right: 84, bottom: 28, left: 64 };

function StepChart({ history, lastSeen, title }: Loaded & { title: string }) {
  const [active, setActive] = useState<number | null>(null);
  const descId = useId();

  const geometry = useMemo(() => {
    const times = history.map((p) => new Date(p.recorded_at).getTime());
    const end = Math.max(new Date(lastSeen).getTime(), times[times.length - 1]);
    const t0 = times[0];
    const t1 = end > t0 ? end : t0 + 86_400_000;
    const prices = history.map((p) => p.price);
    const lo = Math.min(...prices);
    const hi = Math.max(...prices);
    const span = hi - lo || hi * 0.05 || 1;
    const yMin = lo - span * 0.15;
    const yMax = hi + span * 0.15;
    const x = (t: number) => PAD.left + ((t - t0) / (t1 - t0)) * (W - PAD.left - PAD.right);
    const y = (v: number) => PAD.top + (1 - (v - yMin) / (yMax - yMin)) * (H - PAD.top - PAD.bottom);

    const pts = history.map((p, i) => ({ x: x(times[i]), y: y(p.price), ...p }));
    let d = `M${pts[0].x},${pts[0].y}`;
    for (let i = 1; i < pts.length; i++) d += ` H${pts[i].x} V${pts[i].y}`;
    d += ` H${x(t1)}`;
    const ticks = [0, 1, 2, 3].map((i) => yMin + ((yMax - yMin) * i) / 3);
    return { pts, d, ticks, y, xEnd: x(t1) };
  }, [history, lastSeen]);

  const { pts, d, ticks, y, xEnd } = geometry;
  const last = pts[pts.length - 1];
  const shown = active === null ? null : pts[active];

  function nearest(event: PointerEvent<SVGRectElement>) {
    const box = event.currentTarget.ownerSVGElement!.getBoundingClientRect();
    const px = ((event.clientX - box.left) / box.width) * W;
    let best = 0;
    for (let i = 1; i < pts.length; i++) if (Math.abs(pts[i].x - px) < Math.abs(pts[best].x - px)) best = i;
    setActive(best);
  }

  function onKey(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === "ArrowRight") setActive((i) => Math.min((i ?? -1) + 1, pts.length - 1));
    else if (event.key === "ArrowLeft") setActive((i) => Math.max((i ?? pts.length) - 1, 0));
    else if (event.key === "Escape") setActive(null);
    else return;
    event.preventDefault();
  }

  return (
    <figure className="price-chart">
      <figcaption className="mb-1 text-sm font-medium">Price history</figcaption>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-auto w-full max-w-[640px] focus:outline-2 focus:outline-offset-2 focus:outline-[var(--chart-series)]"
          role="img"
          aria-label={`Price history for ${title}`}
          aria-describedby={descId}
          tabIndex={0}
          onKeyDown={onKey}
          onBlur={() => setActive(null)}
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke="var(--chart-grid)" strokeWidth={1} />
              <text x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="chart-axis">
                {formatINRShort(t)}
              </text>
            </g>
          ))}
          <text x={pts[0].x} y={H - 8} textAnchor="start" className="chart-axis">
            {formatDate(pts[0].recorded_at)}
          </text>
          <text x={xEnd} y={H - 8} textAnchor="end" className="chart-axis">
            {formatDate(lastSeen)}
          </text>

          <path d={d} fill="none" stroke="var(--chart-series)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />

          {shown && (
            <line x1={shown.x} x2={shown.x} y1={PAD.top} y2={H - PAD.bottom} stroke="var(--text-secondary)" strokeWidth={1} />
          )}
          {pts.map((p, i) => (
            <circle
              key={p.recorded_at}
              cx={p.x}
              cy={p.y}
              r={i === active ? 6 : 4}
              fill="var(--chart-series)"
              stroke="var(--chart-surface)"
              strokeWidth={2}
            />
          ))}
          {/* Direct label on the current price only. */}
          <text x={xEnd + 6} y={last.y} dy="0.32em" className="chart-label">
            {formatINRShort(last.price)}
          </text>

          <rect
            x={PAD.left}
            y={PAD.top}
            width={W - PAD.left - PAD.right}
            height={H - PAD.top - PAD.bottom}
            fill="transparent"
            onPointerMove={nearest}
            onPointerLeave={() => setActive(null)}
          />
        </svg>
        {shown && (
          <div
            className="chart-tooltip"
            style={{ left: `${(shown.x / W) * 100}%`, top: `${(shown.y / H) * 100}%` }}
            role="status"
          >
            <strong>{formatINR(shown.price)}</strong>
            <span>{formatDate(shown.recorded_at)}</span>
          </div>
        )}
      </div>
      <p id={descId} className="sr-only">
        {history.length} prices from {formatINR(history[0].price)} to {formatINR(last.price)}. Use the arrow keys to step
        through price changes, or open the table below.
      </p>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-[var(--text-secondary)]">Price changes as a table</summary>
        <table className="mt-2 tabular-nums">
          <thead>
            <tr className="text-left text-[var(--text-secondary)]">
              <th className="pr-6 font-normal">Date</th>
              <th className="pr-6 font-normal">Price</th>
              <th className="font-normal">Change</th>
            </tr>
          </thead>
          <tbody>
            {history.map((p, i) => {
              const delta = i === 0 ? null : p.price - history[i - 1].price;
              return (
                <tr key={p.recorded_at}>
                  <td className="pr-6">{formatDate(p.recorded_at)}</td>
                  <td className="pr-6">{formatINR(p.price)}</td>
                  <td>{delta === null ? "first seen" : `${delta > 0 ? "+" : "−"}${formatINR(Math.abs(delta))}`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
