# S1-E03: The Brain Proposes, the Heart Decides

You'll watch a simulated thermostat's mock AI suggest a change that waits for your yes, and see that its HEART tells
your own request apart from the AI's.

| Example | What you'll see |
|---|---|
| [ex1-ai-suggestion-waits](ex1-ai-suggestion-waits/) | The mock AI proposes a lower night temperature. It waits and never runs on its own. The owner key can't approve it either. When you approve it in the "owner's app", the change is applied |
| [ex2-button-is-not-a-yes](ex2-button-is-not-a-yes/) | Your own setpoint change waits for a press of the thermostat's button, and the press approves it. The same press does not approve the AI's suggestion, and you can turn the suggestion down without any proof |

Both use only Python 3 and `curl`, and the thermostat simulator in this repository, run with `--no-monitor`, so
nothing leaves your machine.
