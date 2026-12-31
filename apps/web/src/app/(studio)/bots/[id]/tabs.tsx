"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function Tabs({ botId }: { botId: string }) {
  const pathname = usePathname();
  const tabs = [
    { href: `/bots/${botId}`, label: "Facts" },
    { href: `/bots/${botId}/behaviour`, label: "Behaviour" },
    { href: `/bots/${botId}/test`, label: "Try it" },
    { href: `/bots/${botId}/install`, label: "Install" },
  ];

  return (
    <nav aria-label="Assistant" className="mt-3 mb-6 flex gap-6 border-b border-neutral-200">
      {tabs.map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          aria-current={pathname === href ? "page" : undefined}
          className="-mb-px border-b-2 border-transparent py-3 text-neutral-600 aria-[current=page]:border-brand aria-[current=page]:font-medium aria-[current=page]:text-neutral-900"
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
