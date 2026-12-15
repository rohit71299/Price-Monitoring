import { SearchApp } from "./_components/SearchApp";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Price Monitor</h1>
        <p className="text-[var(--text-secondary)]">
          Compare used-car prices across Cars24, CarDekho and Spinny.
        </p>
      </header>
      <SearchApp />
    </main>
  );
}
