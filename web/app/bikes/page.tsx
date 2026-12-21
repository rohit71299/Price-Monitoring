import type { Metadata } from "next";

import { SiteShell } from "../_components/SiteShell";

export const metadata: Metadata = {
  title: "Used bike prices — Price Monitor",
  description:
    "Compare used-bike and scooter prices across BikeWale, BikeDekho and Droom, with the cheapest highlighted and price history for every listing.",
};

export default function BikesPage() {
  return <SiteShell vertical="bikes" />;
}
