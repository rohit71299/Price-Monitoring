import type { Metadata } from "next";

import { SiteShell } from "../_components/SiteShell";

export const metadata: Metadata = {
  title: "Used car prices — Price Monitor",
  description:
    "Compare used-car prices across Cars24, CarDekho and Spinny, with the cheapest highlighted and price history for every listing.",
};

export default function CarsPage() {
  return <SiteShell vertical="cars" />;
}
