// @vitest-environment jsdom
import { render, screen, fireEvent } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { Tree } from "./Elements";
it("collapses folders and opens a full path", () => {
  const select = vi.fn();
  render(<Tree active="" paths={["src/util.py", "main.py"]} open={select} />);
  fireEvent.click(screen.getByText("src"));
  expect(screen.queryByText("util.py")).toBeNull();
  fireEvent.click(screen.getByText("src"));
  fireEvent.click(screen.getByText("util.py"));
  expect(select).toHaveBeenCalledWith("src/util.py");
});
