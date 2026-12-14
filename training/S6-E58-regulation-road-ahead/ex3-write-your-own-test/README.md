# Example 3: a test you write yourself

**What it shows.** In the episode ([S6-E58: Regulation and the Road Ahead](../)), every document stays a candidate
until it passes an exit rule, and one of its conditions is that *every "shall" cites a test*. The standard measures
that with its own tool,
[`must_trace.py`](../../../specification_heartcortex/Version1/tools/must_trace.py), and it still finds requirements
with no test yet. The book ends with an invitation: the most useful contribution is a test written from the text
alone, by someone who is not its author.

Here you take one of those untested requirements, Part 3, HC 3.9(1), *"A system shall not put in its instance name
the name, address or any other identifier of its user or owner"*, and run a black-box test for it,
[`instance_test.py`](instance_test.py), on your own `my-heart`. Then you break the rule on purpose and see the test
catch it. Read the script: it is short, and it is yours to improve.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) (Example 2 leaves it as it
  is). If you have none, from this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

- Ports 43278 and 43279 free, and no folder `~/my-heart-alice`.

## Steps

**1. Count the requirements that have no test.** From this folder, keep the path to the tool in a variable, then
run it:

```sh
MT=../../../specification_heartcortex/Version1/tools/must_trace.py
python3 $MT | tail -n 1
```

```text
must_trace: 2254 requirement clauses, 2165 tested, 6 not executable, 83 untested
```

Run it without `| tail -n 1` for the table per document.

**2. Find the one this example tests.**

```sh
python3 $MT --list | grep -F 'HC 3.9(1)'
```

```text
- HC 3.9(1) | **Instance** | Which copy of the system. A system shall not put in its instance name the name, address or any other identifier of its user or owner (no test yet). | `unit-12`, `browser-7f2c` |
```

**3. Start your HEART** in the background, its messages in `heart.log`:

```sh
cd ~/my-heart
python3 heart.py > heart.log 2>&1 &
cd - > /dev/null
```

**4. Run your test on it.** `--name` adds a word the test must not find; here a made-up owner, Alice:

```sh
python3 instance_test.py --name alice; echo "exit $?"
```

```text
instance in the Pulse:  laptop-1
instance in the source: laptop-1
checked: login name
checked: host name
checked: given name
PASS HC 3.9(1): no known identifier of the user in the instance name
exit 0
```

**5. Break the rule on purpose.** Make a second copy whose instance name holds the owner's name, on port 43279, and
test it:

```sh
INSTANCE=alice-laptop PORT=43279 sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart-alice
cd ~/my-heart-alice
python3 heart.py > heart.log 2>&1 &
cd - > /dev/null
python3 instance_test.py http://127.0.0.1:43279 --name alice; echo "exit $?"
```

```text
…
103:INSTANCE = "alice-laptop"                      # CHANGE: must not identify a person
…
instance in the Pulse:  alice-laptop
instance in the source: alice-laptop
checked: login name
checked: host name
checked: given name
FAIL HC 3.9(1): the instance name holds the given name 'alice'
exit 1
```

> Recorded on test ports (`instance_test.py http://127.0.0.1:<port>`); with the defaults, as above, the output is the
> same. If your own login name happens to be `alice`, step 4 fails too: use another made-up name.

## What to notice

- **The standard says where it is not yet tested.** 83 requirement clauses have no test today, and `must_trace.py`
  lists each one with its HC number. Until that number reaches zero for a part, and two independent implementations
  pass its tests, the part stays a candidate.
- **Written from the text alone.** The test was written from one sentence of Part 3, not from the template's code,
  and it reads the HEART only through its public API, so it works on any HEART, in any language.
- **It caught a real mistake.** The template's own comment says the instance *must not identify a person*; the test
  turns that comment into a pass or a fail.
- **A pass is evidence, not proof.** The test checks only the identifiers it knows: your login name, the host name
  and the words you give. An address, a phone number or an e-mail name would need more checks. Writing them is the
  next step, and the kind of contribution the book asks for.
- **The values stay private.** The script prints what it checked, but the login and host names only if it finds
  them in the instance name, so you can share its output.

## Stop and clean up

```sh
kill %1 %2
rm -rf ~/my-heart-alice
```

(`%1` and `%2` are the two HEARTs started in this terminal: check with `jobs`.) Keep `~/my-heart`. The
`heart.log` in it can go: `rm ~/my-heart/heart.log`.
