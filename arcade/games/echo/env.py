"""Harness self-test 'game': count to 5 with the step tool. Not a benchmark."""
from claude_agent_sdk import tool
from arcade.core.env import GameEnv

EPISODE_LIMITS = {"max_continues": 2, "max_turns": 30, "wall_s": 300}


class Env(GameEnv):
    name = "echo"
    system_prompt = "You play a counting game using the step tool."

    async def start(self):
        self.n, self.wasted = 0, 0

    def task_prompt(self):
        return "Call step with value 1, then 2, then 3, then 4, then 5. One call at a time."

    def tools(self):
        @tool("step", "Submit the next number.", {"value": int})
        async def step(args):
            ok = args["value"] == self.n + 1
            self.n += ok; self.wasted += not ok
            r = f"count is {self.n}" + (" — GAME OVER" if self.n >= 5 else "")
            self.log_action("step", args, r); return self.text(r)
        return [step]

    def is_done(self): return self.n >= 5
    def metrics(self): return {"count": self.n, "wasted": self.wasted}
