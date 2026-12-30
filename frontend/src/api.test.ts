import { expect, it } from "vitest";
import { actionFor } from "./api";
it("maps demo requests to supported workflows", () => {
  expect(actionFor("run the tests", false)).toBe("test");
  expect(actionFor("repair my file", false)).toBe("debug");
  expect(actionFor("explain this function", false)).toBe("explain");
  expect(actionFor("make an API", true)).toBe("edit");
});
