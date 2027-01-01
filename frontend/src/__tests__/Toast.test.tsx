import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ToastProvider, useToast } from "../components/Toast";

function Trigger({ messages }: { messages: string[] }) {
  const { notify } = useToast();
  return (
    <button
      type="button"
      onClick={() => messages.forEach((message) => notify(message, "success"))}
    >
      连发通知
    </button>
  );
}

function renderTrigger(messages: string[]) {
  return render(
    <ToastProvider>
      <Trigger messages={messages} />
    </ToastProvider>,
  );
}

describe("Toast", () => {
  it("连发 5 条时只显示最新 3 条，其余折叠成计数提示", () => {
    renderTrigger(["一", "二", "三", "四", "五"]);

    fireEvent.click(screen.getByRole("button", { name: "连发通知" }));

    expect(screen.getAllByRole("status")).toHaveLength(3);
    expect(screen.getByText("四")).toBeTruthy();
    expect(screen.getByText("五")).toBeTruthy();
    expect(screen.queryByText("一")).toBeNull();
    expect(screen.getByText("还有 2 条通知")).toBeTruthy();
  });

  it("逐条关闭后可见条数与计数提示同步收敛", () => {
    renderTrigger(["一", "二", "三", "四", "五"]);

    fireEvent.click(screen.getByRole("button", { name: "连发通知" }));
    fireEvent.click(screen.getAllByRole("button", { name: "关闭通知" })[0]);

    expect(screen.getAllByRole("status")).toHaveLength(3);
    expect(screen.getByText("还有 1 条通知")).toBeTruthy();

    fireEvent.click(screen.getAllByRole("button", { name: "关闭通知" })[0]);

    expect(screen.getAllByRole("status")).toHaveLength(3);
    expect(screen.queryByText(/还有 \d+ 条通知/)).toBeNull();
  });
});
