# A run in parts on GitHub Actions and GitLab CI

`skein ci init github|gitlab --level 2 [flow]` writes a job for each line of a flow. The platform then shows where a run stands, each job has only its own tags and secrets, and a failed job can be run again. The logic of the flow stays in Skein: each job runs one `skein part` command ([Core: a run in parts](https://github.com/iRavenIO/Skein/blob/main/docs/21-run-controls.md#a-run-in-parts-skein-part)).

What was tried:

- **On GitLab**, a flow of four lines ran on hosted runners with the file as it was written, once to its end and once with a line that fails.
- **On GitHub**, no job ran yet.
- On a computer, the commands of the files ran in fresh copies of a project. Runner tags, secrets and a remote store were not tried on a platform.

On GitLab the jobs have no `stage`, so they are in the stage `test`. If your `.gitlab-ci.yml` has a list of `stages`, that name must be in it.

## The jobs

| Job | Command |
|---|---|
| The first line | `skein part start <flow> --to=<key>` |
| Each line in the middle | `skein part next "$SKEIN_RUN" --to=<key>` |
| The last line | `skein part next "$SKEIN_RUN"` |
| `<flow>-end`, which always runs | `skein part end "$SKEIN_RUN"`, then the export of the run into `out/` |

- A job is named `<file>-<number>-<key>`. Only lower case letters, digits and `-` are kept. A name that is taken gets a number. No other text of a flow goes into the file.
- A flow file and its folders may have letters, digits, `_`, `-`, `.` and `/` only, and no name starts with `-`. Any other path is refused.
- A later job goes on only while the run is paused. When a job fails, the later ones do not start, and `<flow>-end` gives the status of the run. Exit status 5 is a warning.
- Without a flow, the file has the jobs of every flow of the flows folder. GitHub and GitLab each get one file.
- A flow that is one part is one job, as without `--level`, and the command says why. A `SERVE` or a `WATCH` in the `BACKGROUND` makes a flow one job.
- GitLab gives a job 50 `needs` at most. Without a remote store, `<flow>-end` needs every job of its flow, so a flow of more than 50 parts is refused. Join lines with `[ci] together`, or use a remote store.

## The state between jobs

| Project | What goes from job to job |
|---|---|
| With `[store] url` for a remote store | Nothing. The jobs get the secrets of the store. |
| Without it | The whole `.runs` folder, hidden files included, and `logs/`, as one tar file: `skein-state.tar` on GitHub, `.skein-state/<job>.tar` on GitLab. Also after a failed job. |

- The artifacts can hold the data of the run. In a public repository, anyone who is signed in can download them.

Records of `ONCE … {value}` and `{last.…}` must outlive a pipeline. That needs the remote store, and the command says so.

**Two pipelines do not mix their runs.** An artifact belongs to its own pipeline, and each run has its own id. No job waits for another pipeline. With a remote store, a second pipeline that comes to a `ONCE` line uses the outputs of the record when the line is done, and fails the line with `interrupted` when the first is still at it. Without a remote store the two pipelines share no records, so both do the line.

## When a job failed

| Store | What a repeated job does | How to do the failed lines again |
|---|---|---|
| Folder (no remote store) | It starts from what the job before it left, and runs its lines again. | Repeat the job. |
| Remote | The run is in the store, and it is over. The job gives the status of the run and runs nothing. | Start a new pipeline, or use `skein rerun <run> --from <line>` on a machine that has the settings of the store. |

- On GitHub, "Re-run failed jobs" also runs the jobs behind the failed one, and `<flow>-end`.
- On GitLab, run `<flow>-end` again by hand after a repeated job. It does not start again by itself.
- `skein rerun` also works with a folder store: unpack the tar file of the failed job into the project first.

## What you set

| Need | In `skein.toml` |
|---|---|
| A flow with `ONCE` | `[project]` with `name`. A record holds the name, which is otherwise that of the folder. The command refuses a flow without it. |
| Lines that share a machine | `[ci]` with `together = [["first key", "next key"]]`. What a job leaves on its machine is gone in the next one: a changed file of the checkout, an installed tool, a file in `/tmp`. |

- **Secrets.** The file has names only. In GitHub, each job has those of its own lines. GitLab gives every CI/CD variable to every job, so the file only lists which job reads which.
- **Tags.** A line with `REQUIRES [gpu]` runs on `runs-on: [self-hosted, gpu]` in GitHub, and on `tags: [gpu]` in GitLab. A job without a tag runs on `ubuntu-latest`, or on any runner of GitLab.
- **Approvals.** A `WAIT` line waits inside its job, up to the time limit of a job on the platform.
