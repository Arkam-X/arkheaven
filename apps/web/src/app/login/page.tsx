import { LoginForm } from "./login-form";

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { error } = await searchParams;

  return (
    <main className="mx-auto max-w-sm px-6 py-20">
      <h1 className="text-2xl font-semibold">Log in to Arkheaven</h1>
      <p className="mt-2 text-neutral-600">New here? This also creates your account.</p>
      {error && (
        <p role="alert" className="mt-4 text-red-700">
          That login link did not work. It may have expired or been opened in a different browser.
        </p>
      )}
      <LoginForm />
    </main>
  );
}
