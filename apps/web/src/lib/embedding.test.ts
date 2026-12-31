import { expect, test } from "vitest";
import { framePolicy, mayEmbed } from "./embedding";

test("nobody may embed a bot without allowed websites", () => {
  expect(framePolicy([])).toBe("frame-ancestors 'none'");
  expect(mayEmbed("https://cafe.in", [])).toBe(false);
});

test("the policy covers the address with and without www", () => {
  expect(framePolicy(["cafe.in"])).toBe(
    "frame-ancestors https://cafe.in:* http://cafe.in:* https://www.cafe.in:* http://www.cafe.in:*",
  );
});

test.each([
  ["https://cafe.in", true],
  ["https://www.cafe.in", true],
  ["http://shop.in:8080", true],
  ["https://evil.in", false],
  ["https://cafe.in.evil.in", false],
  ["https://notcafe.in", false],
  ["https://other.cafe.in", false],
  ["null", false],
  [null, false],
])("%s may embed: %s", (origin, allowed) =>
  expect(mayEmbed(origin, ["cafe.in", "www.shop.in"])).toBe(allowed),
);
