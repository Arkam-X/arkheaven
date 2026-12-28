"use client";

export default function ErrorPage({ retry }: { error: Error; retry: () => void }) {
  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <h1 className="text-2xl font-semibold">Something went wrong</h1>
      <p className="mt-2 text-neutral-600">We could not load this page. Please try again.</p>
      <button onClick={retry} className="mt-6 rounded-md border border-neutral-400 px-4 py-2">
        Try again
      </button>
    </main>
  );
}
