import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { framePolicy } from "@/lib/embedding";
import { fetchPublicBot } from "@/lib/public-bot";
import { SUPABASE_KEY, SUPABASE_URL } from "@/lib/supabase/config";

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  return pathname.startsWith("/c/") ? allowEmbedding(pathname) : requireLogin(request);
}

/** Lets only the owner's own websites show their chat page. If in doubt, nobody may. */
async function allowEmbedding(pathname: string) {
  let domains: string[] = [];
  const [, publicId] = pathname.match(/^\/c\/([\w-]+)$/) ?? [];
  if (publicId) {
    try {
      domains = (await fetchPublicBot(publicId)).allowed_domains;
    } catch {} // The page itself tells visitors what is wrong.
  }
  const response = NextResponse.next();
  response.headers.set("Content-Security-Policy", framePolicy(domains));
  return response;
}

/** Keeps the login fresh and sends logged-out owners to the login page. */
async function requireLogin(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabase = createServerClient(SUPABASE_URL, SUPABASE_KEY, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (cookies) => {
        cookies.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        cookies.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
      },
    },
  });

  const { data } = await supabase.auth.getClaims();
  if (!data) {
    const login = request.nextUrl.clone();
    login.pathname = "/login";
    login.search = "";
    return NextResponse.redirect(login);
  }
  return response;
}

export const config = {
  matcher: ["/((?!login|widget\\.js|auth/callback|_next/static|_next/image|favicon.ico).*)"],
};
