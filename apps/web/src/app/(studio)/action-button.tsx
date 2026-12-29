"use client";

import { useSave, type Result } from "@/lib/use-save";

/** A button that runs one action, such as deleting something. Looks like a link by default. */
export function ActionButton(props: {
  action: () => Promise<Result>;
  label: string;
  accessibleLabel?: string;
  confirm?: string;
  className?: string;
}) {
  const { submit, saving, error } = useSave(props.action);

  return (
    <form
      onSubmit={(event) => {
        if (props.confirm && !window.confirm(props.confirm)) event.preventDefault();
        else submit(event);
      }}
    >
      <button
        disabled={saving}
        aria-label={props.accessibleLabel}
        className={
          props.className ?? "min-h-11 px-2 text-neutral-700 underline disabled:opacity-60"
        }
      >
        {props.label}
      </button>
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </form>
  );
}
