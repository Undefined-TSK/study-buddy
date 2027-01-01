import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProfilePanel } from "../components/ProfilePanel";
import { ToastProvider } from "../components/Toast";
import { makeProfile, makeTopic } from "../test/fixtures";

vi.mock("../api", () => ({
  api: { getProfile: vi.fn(), getTopics: vi.fn(), updateProfile: vi.fn() },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "操作未完成，请稍后重试。",
}));

const { api } = await import("../api");
const mockedApi = vi.mocked(api, true);

const emptyPage = { items: [], limit: 60, offset: 0, total: 0 };

function renderPanel() {
  return render(
    <ToastProvider>
      <ProfilePanel spaceId="space-1" />
    </ToastProvider>,
  );
}

describe("ProfilePanel", () => {
  it("渲染已保存的画像：日期、时长、自评、薄弱考点与补充说明", async () => {
    mockedApi.getProfile.mockResolvedValue(makeProfile());
    mockedApi.getTopics.mockResolvedValue({
      ...emptyPage,
      total: 1,
      items: [makeTopic()],
    });

    renderPanel();

    expect(await screen.findByRole("heading", { name: "空间画像" })).toBeTruthy();
    expect((screen.getByLabelText("考试日期") as HTMLInputElement).value).toBe("2027-01-20");
    expect((screen.getByLabelText("每日可用分钟") as HTMLInputElement).value).toBe("90");
    expect((screen.getByRole("radio", { name: /基础薄弱/ }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByRole("radio", { name: /暂不判断/ }) as HTMLInputElement).checked).toBe(
      false,
    );
    expect(
      (screen.getByRole("checkbox", { name: "定积分的定义" }) as HTMLInputElement).checked,
    ).toBe(true);
    expect((screen.getByLabelText("补充说明") as HTMLTextAreaElement).value).toBe(
      "极限与连续比较薄。",
    );
    expect((screen.getByRole("button", { name: "保存画像" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
  });

  it("画像为空且还没有考点时，各字段回到默认值并提示先去分析考点", async () => {
    mockedApi.getProfile.mockResolvedValue(
      makeProfile({
        exam_date: null,
        notes: null,
        weak_topic_ids: [],
        self_level: "unknown",
        daily_minutes: 60,
      }),
    );
    mockedApi.getTopics.mockResolvedValue(emptyPage);

    renderPanel();

    expect(await screen.findByRole("heading", { name: "空间画像" })).toBeTruthy();
    expect((screen.getByLabelText("考试日期") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("每日可用分钟") as HTMLInputElement).value).toBe("60");
    expect((screen.getByRole("radio", { name: /暂不判断/ }) as HTMLInputElement).checked).toBe(
      true,
    );
    expect((screen.getByLabelText("补充说明") as HTMLTextAreaElement).value).toBe("");
    expect(screen.getByText("还没有考点，先去「考点」面板分析一次。")).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
  });
});
