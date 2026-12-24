import { redirect } from "next/navigation";
import { apiGet, type Me } from "@/lib/api";
import { createClient } from "@/lib/supabase/server";

async function logOut() {
  "use server";
  const supabase = await createClient();
  await supabase.auth.signOut({ scope: "local" });
  redirect("/login");
}

export default async function Home() {
  const supabase = await createClient();
  const { data } = await supabase.auth.getSession();
  if (!data.session) redirect("/login");

  const me = await apiGet<Me>("/v1/me", data.session.access_token);

  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <h1 className="text-2xl font-semibold">{me.workspace.name}</h1>
      <p className="mt-2 text-neutral-600">Logged in as {me.email}</p>
      <form action={logOut} className="mt-6">
        <button className="rounded-md border border-neutral-400 px-4 py-2">Log out</button>
      </form>
    </main>
  );
}
