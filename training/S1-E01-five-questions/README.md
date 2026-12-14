# S1-E01: AI Is Moving Into Every Device: Five Questions No Product Can Answer

Run a simulated smart thermostat with a HEART on your own computer, ask it the episode's five questions with `curl`,
then break its boiler and watch the HEART explain the fault in plain words.

## Examples

1. [Ask a thermostat the five questions](ex1-five-questions/README.md): healthy? what can you do? what may you share?
   who approved it? how is your AI stopped? Each one answered by a standard HEART endpoint.
2. [Break the boiler, and watch the HEART explain it](ex2-staged-fault/README.md): a staged fault, a standard fault
   code, a plain-language explanation with its evidence, and the fault resolving, with no network and no AI.

You need only Python 3 and `curl`. Every simulator runs with `--no-monitor`, so nothing leaves your computer.
