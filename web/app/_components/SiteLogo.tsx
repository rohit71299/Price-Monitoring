import { SOURCES } from "@/lib/catalog";

import { sourceLabel } from "./format";

/** A site's logo with its name. Falls back to the name alone for unknown sources. */
export function SiteLogo({
  source,
  size = 20,
  showName = true,
  className = "",
}: {
  source: string;
  size?: number;
  showName?: boolean;
  className?: string;
}) {
  const info = SOURCES[source];
  return (
    <span className={`inline-flex items-center gap-1.5 ${className}`}>
      {info && (
        // Small static brand icons; next/image adds nothing here.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={info.logo}
          alt={showName ? "" : info.label}
          width={size}
          height={size}
          className="shrink-0 rounded-[22%]"
        />
      )}
      {(showName || !info) && <span className="font-semibold">{sourceLabel(source)}</span>}
    </span>
  );
}
