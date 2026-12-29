import Link from "next/link";

export default function StudioLayout({ children }: LayoutProps<"/">) {
  return (
    <>
      <header className="border-b border-neutral-200">
        <div className="mx-auto flex max-w-2xl items-center justify-between px-4">
          <Link href="/" className="py-3 text-lg font-semibold text-brand">
            Arkheaven
          </Link>
          <Link href="/account" className="py-3">
            Account
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-2xl px-4 py-6">{children}</main>
    </>
  );
}
