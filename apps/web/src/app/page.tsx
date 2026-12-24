import { isApiHealthy } from "@/lib/api";

export default async function Home() {
  const healthy = await isApiHealthy();

  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <h1 className="text-2xl font-semibold">Arkheaven</h1>
      <p className="mt-2 text-neutral-600">API status: {healthy ? "running" : "unavailable"}</p>
    </main>
  );
}
