import { describe, expect, it } from "vitest";
import { addRootClass } from "./rootClass";

describe("addRootClass", () => {
  it("pose la classe, puis la retire au nettoyage", () => {
    const classes = new Set<string>(["autre"]);
    const root = {
      classList: {
        add: (name: string) => void classes.add(name),
        remove: (name: string) => void classes.delete(name),
      },
    };

    const cleanup = addRootClass(root, "remote-locked");
    expect([...classes]).toEqual(["autre", "remote-locked"]);
    cleanup();
    expect([...classes]).toEqual(["autre"]);
  });
});
