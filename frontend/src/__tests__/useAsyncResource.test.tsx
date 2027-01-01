import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useAsyncResource } from "../useAsyncResource";

describe("useAsyncResource", () => {
  it("首次请求开始时处于加载态，成功后写入数据并结束加载", async () => {
    const fetcher = vi.fn().mockResolvedValue(["第一条资料"]);
    const { result } = renderHook(() =>
      useAsyncResource<string[]>(fetcher, { initialData: [] }),
    );

    expect(result.current.loading).toBe(true);
    expect(result.current.data).toEqual([]);

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toEqual(["第一条资料"]);
    expect(result.current.error).toBeNull();
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("请求失败时记录错误文案并回调 onError", async () => {
    const onError = vi.fn();
    const fetcher = vi.fn().mockRejectedValue(new Error("无法连接服务器"));
    const { result } = renderHook(() =>
      useAsyncResource<string[]>(fetcher, { initialData: [], onError }),
    );

    await waitFor(() => expect(result.current.error).toBe("无法连接服务器"));
    expect(result.current.loading).toBe(false);
    expect(result.current.data).toEqual([]);
    expect(onError).toHaveBeenCalledWith("无法连接服务器");
  });

  it("reload 会重新请求，成功后清空上一次的错误", async () => {
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new Error("第一次失败"))
      .mockResolvedValueOnce(["重试成功"]);
    const { result } = renderHook(() =>
      useAsyncResource<string[]>(fetcher, { initialData: [] }),
    );

    await waitFor(() => expect(result.current.error).toBe("第一次失败"));

    act(() => result.current.reload());

    await waitFor(() => expect(result.current.data).toEqual(["重试成功"]));
    expect(result.current.error).toBeNull();
    expect(result.current.loading).toBe(false);
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("silent 刷新不进入加载态，成功时也不触发全局错误通知", async () => {
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new Error("轮询失败"))
      .mockResolvedValueOnce(["轮询结果"]);
    const onError = vi.fn();
    const { result } = renderHook(() =>
      useAsyncResource<string[]>(fetcher, { initialData: [], onError }),
    );

    await waitFor(() => expect(result.current.error).toBe("轮询失败"));
    onError.mockClear();

    await act(async () => {
      await result.current.refresh(true);
    });

    expect(result.current.loading).toBe(false);
    expect(result.current.data).toEqual(["轮询结果"]);
    expect(onError).not.toHaveBeenCalled();
  });
});
