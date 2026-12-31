import {{ describe, expect, it }} from "vitest";

import {{ hello }} from "../src/index";

describe("hello", () => {{
  it("greets", () => {{
    expect(hello()).toBe("Hello from TypeScript!");
  }});
}});
