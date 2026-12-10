# Implementation plans

One folder per phase, written before the phase starts: `YYYY-MM-DD-phase-NN-slug/`. The spec says **what** must be true when the phase ends ([`../specs/`](../specs/README.md)); the plan says how the work is split. When the two disagree, the spec wins and the plan is fixed. When the plan and the code disagree, the code wins and the plan is fixed.

The plan is split so that each piece can be followed and reviewed on its own: a short `README.md` with what every task shares, and one file per task.

```text
docs/plans/2026-11-28-phase-01-walking-skeleton/
  README.md                       what every task shares, and the task index
  task-00-prepare.md
  task-01-toolchain-and-first-ci-jobs.md
  ...
  task-11-close-the-phase.md      the last task closes the phase
```

## The phase `README.md`

Keep it to what a reader of any task needs, in this order:

1. **Header:** the spec it implements, who executes it, the branch.
2. **Goal and approach:** a few lines on the order of the work and why.
3. **Global constraints:** rules every task follows.
4. **Versions:** what is pinned, with the date it was checked and against what.
5. **Decisions this plan makes:** each one a task depends on, changeable before that task starts.
6. **Layout after the phase:** the folders and files the phase leaves.
7. **Pre-mortem:** state transitions and repeats, concurrency, side effects before and after commit, config defaults read from code or documentation, and what the phase removes.
8. **Review focus:** the failure modes the tests must catch, each with the task that owns its test.
9. **Tasks:** a table with the number, the file, the commit and the status (`todo`, `in progress`, `done`).
10. **Spec coverage:** each scope item of the spec and the tasks that deliver it.
11. **Usage report**, when agents did part of the work: role, task, model, tokens, duration and fix rounds.

## A task file

`task-NN-slug.md`, where `NN` is two digits and `slug` comes from the title. The sections below are always in this order; leave out the ones a task does not need.

```markdown
# Task NN: Title

- **Phase:** [NN, name](README.md)
- **Status:** todo | in progress | done
- **Depends on:** task NN, or none
- **Commit:** `type(scope): subject`

## Files

What it creates and what it modifies.

## Produces

The contracts later tasks rely on: names, signatures, tables, targets.

## Steps

- [ ] One checkbox per step, each a change that can be checked.

## Tests

- [ ] The tests, by name, and what each proves.

## Verify

The commands that prove the task, with the result expected, and how to prove the checks are real (break it once, see it fail, restore).

## Evidence

What was seen, recorded when the task ran: command or action, result, UTC time.

## As built

Only what differed from the text above, with the reason. The task that closes the phase folds each item into the text and leaves here the ones worth keeping as a lesson.
```

Rules:

- The status in the task header and in the index change together.
- Evidence goes in the task that produced it. The pull request links or repeats it.
- Findings from a review of the task, and their fixes, go in the task file as a follow-ups section before "As built".
- A plan written before 2026-12-09 was one file. Phase 01 was split into this format after it closed, without changing its content.
