import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// 每个用例结束后卸载组件树，避免 DOM 残留导致查询命中上一个用例的节点。
afterEach(cleanup);
