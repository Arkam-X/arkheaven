import type { Credential, Me } from "@/lib/api";
import { PROVIDERS } from "@/lib/providers";
import { apiGet } from "@/lib/session";
import { ActionButton } from "../action-button";
import { deleteKey, logOut } from "../actions";
import { KeyForm } from "../key-form";

export default async function AccountPage() {
  const [me, keys] = await Promise.all([
    apiGet<Me>("/v1/me"),
    apiGet<Credential[]>("/v1/credentials"),
  ]);

  return (
    <>
      <h1 className="text-2xl font-semibold">Account</h1>
      <p className="mt-2 break-words text-neutral-600">Logged in as {me.email}</p>
      <form action={logOut} className="mt-4">
        <button className="button-plain">Log out</button>
      </form>

      <h2 className="mt-10 text-xl font-semibold">AI keys</h2>
      <p className="mt-2 text-neutral-600">
        {me.trial_replies_left > 0
          ? `You have ${me.trial_replies_left} free messages left. After that, your assistant needs your own key. Adding a key now ends the free messages.`
          : "Your assistant uses your own key to write its replies."}
      </p>
      <ul className="mt-4 divide-y divide-neutral-200">
        {keys.map((key) => (
          <li key={key.id} className="flex items-center justify-between gap-4 py-2">
            <span>
              {PROVIDERS[key.provider].name}, ends in {key.last4}
              {key.status !== "active" && (
                <span className="block text-red-700">This key stopped working. Save a new one.</span>
              )}
            </span>
            <ActionButton
              action={deleteKey.bind(null, key.id)}
              label="Remove"
              accessibleLabel={`Remove the ${PROVIDERS[key.provider].name} key`}
              confirm="Remove this key? Your assistant cannot reply without one."
            />
          </li>
        ))}
      </ul>
      <h3 className="mt-6 font-semibold">Add or replace a key</h3>
      <KeyForm />
    </>
  );
}
