/** The addresses an owner's list covers. "cafe.in" also covers "www.cafe.in", and the reverse. */
function withWww(domains: string[]): string[] {
  return domains.flatMap((domain) => [
    domain,
    domain.startsWith("www.") ? domain.slice(4) : `www.${domain}`,
  ]);
}

/** The security header that tells browsers which websites may show a chat page. */
export function framePolicy(domains: string[]): string {
  const sources = withWww(domains).flatMap((domain) => [`https://${domain}:*`, `http://${domain}:*`]);
  return `frame-ancestors ${sources.join(" ") || "'none'"}`;
}

/** Whether a website, given as a browser's Origin header, may show the chat. */
export function mayEmbed(origin: string | null, domains: string[]): boolean {
  return !!origin && URL.canParse(origin) && withWww(domains).includes(new URL(origin).hostname);
}
