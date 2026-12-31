import { expect, test } from "vitest";
import { textOn } from "./theme";

test.each([
  ["#1f2937", "#ffffff"],
  ["#0b5d46", "#ffffff"],
  ["#000000", "#ffffff"],
  ["#ffffff", "#000000"],
  ["#FFEB3B", "#000000"],
  ["#767676", "#000000"],
])("text on %s is %s", (colour, text) => expect(textOn(colour)).toBe(text));
