// frontend/src/lan/TokenPrompt.tsx
import { type FormEvent, useRef, useState } from "react";
import { apiClient } from "../api/client.ts";
import { Button } from "../ui/Button.tsx";
import { Card } from "../ui/Card.tsx";

const reload = () => window.location.reload();

export function TokenPrompt({
  onAuthenticated = reload,
}: {
  readonly onAuthenticated?: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const inFlight = useRef(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || !input.current?.value) return;
    const token = input.current.value;
    input.current.value = "";
    inFlight.current = true;
    setSubmitting(true);
    setError("");
    try {
      const { response } = await apiClient.POST("/api/session", {
        body: { token },
      });
      if (response.status === 204) {
        onAuthenticated();
        return;
      }
      if (response.status === 401) {
        setError("That LAN token was refused. Check the token and try again.");
      } else if (response.status === 429) {
        setError("Too many attempts. Wait before trying again.");
      } else {
        setError("Could not start a LAN session.");
      }
    } catch {
      setError("Could not reach Weatherbot.");
    } finally {
      inFlight.current = false;
      setSubmitting(false);
      input.current?.focus();
    }
  }

  return (
    <Card aria-labelledby="lan-heading" className="mx-auto max-w-md">
      <h1 id="lan-heading" className="text-xl font-bold">Connect to Weatherbot</h1>
      <form
        className="mt-4 flex flex-col gap-3"
        onSubmit={(event) => { void submit(event); }}
      >
        <label htmlFor="lan-token" className="text-sm font-medium">LAN token</label>
        <input
          id="lan-token"
          ref={input}
          type="password"
          autoComplete="off"
          required
          className="rounded-control border border-line-strong bg-surface-inset px-3 py-2 text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
        />
        {error && <p role="alert" className="text-sm text-ink">{error}</p>}
        <Button type="submit" variant="primary" size="md" disabled={submitting}>
          Connect
        </Button>
      </form>
    </Card>
  );
}
