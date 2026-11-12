import { customPolicies, deny, allow } from "failproofai";
customPolicies.add({ name: "echo-no-zero", description: "self-test", match: { events: ["PreToolUse"] },
  fn: async (ctx) => (ctx.toolName === "mcp__echo__step" && ctx.toolInput?.value === 0) ? deny("zero is never right") : allow() });
