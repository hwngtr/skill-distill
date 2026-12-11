---
name: {{name}}
description: Step-by-step method for <the task>, written for {{model}} in {{harness}}. Use when asked to <the task prompt, in short>.
---

# <Task>

## Goal

<One paragraph: what the user wants, and what the finished result looks like.>

## Done means

<The acceptance list, as checks the agent can run itself.>

- [ ] ...

## Before you start

<Harness notes for {{harness}} and {{model}}: how to run long commands, servers and tests without
hanging the tool call; tools this model misuses; output it truncates. Put the exact command to use.>

## Steps

1. **<Step>.** <What to do, the exact command or file.> You should see: <expected result>.
   If you see <X> instead: <what to do>.
2. ...

## Decisions (and why)

<!-- One line per decision: the rule first, then its reason in the same breath.
     The reason is what generalises to cases nobody wrote down; a bare rule gets
     applied blindly where it does not belong. Sweep soft words (reasonably,
     tasteful, where appropriate, try to) before freezing the skill. -->

- <Choice> — <reason in one clause>.

## Don't

- Don't <trap> — <why it fails>.

## Verify before you say you're done

Run these, in order, and fix anything that fails before you report:

```
<exact commands>
```

Then reply with: <what the final message must contain, e.g. how to run the result>.
