import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { SUPABASE_KEY, SUPABASE_URL } from "./config";

export async function createClient() {
  const store = await cookies();

  return createServerClient(SUPABASE_URL, SUPABASE_KEY, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (cookies) => {
        try {
          cookies.forEach(({ name, value, options }) => store.set(name, value, options));
        } catch {
          // Pages cannot set cookies while rendering. src/proxy.ts refreshes them instead.
        }
      },
    },
  });
}
