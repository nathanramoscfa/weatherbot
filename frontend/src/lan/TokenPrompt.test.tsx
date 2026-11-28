// frontend/src/lan/TokenPrompt.test.tsx
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { TokenPrompt } from "./TokenPrompt.tsx";

const { post } = vi.hoisted(() => ({
  post: vi.fn<(path: string, init: { body: { token: string } }) =>
    Promise<{ response: Response }>>(),
}));
vi.mock("../api/client.ts", () => ({ apiClient: { POST: post } }));

beforeEach(() => post.mockReset());

it("submits a password by keyboard and reloads after the session is set", async () => {
  post.mockResolvedValue({ response: new Response(null, { status: 204 }) });
  const reload = vi.fn();
  const user = userEvent.setup();
  const token = crypto.randomUUID();
  render(<TokenPrompt onAuthenticated={reload} />);

  const field = screen.getByLabelText("LAN token");
  await user.tab();
  expect(field).toHaveFocus();
  await user.keyboard(token);
  await user.keyboard("{Enter}");
  await waitFor(() => expect(reload).toHaveBeenCalledOnce());
  expect(post).toHaveBeenCalledExactlyOnceWith("/api/session", { body: { token } });
  expect(field).toHaveValue("");
});

it("explains a rejected token without redisplaying it", async () => {
  post.mockResolvedValue({ response: new Response(null, { status: 401 }) });
  const reload = vi.fn();
  const user = userEvent.setup();
  const token = crypto.randomUUID();
  render(<TokenPrompt onAuthenticated={reload} />);

  const field = screen.getByLabelText("LAN token");
  await user.type(field, token);
  await user.click(screen.getByRole("button", { name: "Connect" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("LAN token was refused");
  expect(field).toHaveValue("");
  expect(screen.queryByText(token)).not.toBeInTheDocument();
  expect(reload).not.toHaveBeenCalled();
});
