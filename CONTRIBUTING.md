# How we work together (Git workflow)

Six people, one repository. These rules keep everyone's work safe.

## One-time setup (every member, inside your Ubuntu VM)

```bash
sudo apt install -y git
git config --global user.name  "Your Name"
git config --global user.email "your-github-email@example.com"
git clone <repo-url> os-project
cd os-project
```

GitHub asks for a login when you push. Use your username and a **personal access token** as the password (GitHub -> Settings -> Developer settings -> Personal access tokens), or set up an SSH key.

## Every working day

```bash
git checkout main
git pull                                  # get everyone's latest merged work
git checkout feature-your-branch          # your own branch (see the table in README.md)
git merge main                            # bring the latest main into your branch

# ... edit your module, run the tests ...

python3 -m unittest discover -s tests -v
git add modules/your_file.py
git commit -m "process_viewer: add filter by user"
git push -u origin feature-your-branch
```

The first time, create your branch: `git checkout -b feature-process-viewer`.

## Rules

1. **Never commit directly to `main`.** Work on your own branch.
2. **Only edit your own module.** If you need a change in someone else's file, ask the owner (or the team lead).
3. **Keep the function names and return shapes** documented at the top of each module. Other people's code calls them.
4. **Run the tests before you push.** A red test must not reach `main`.
5. **Small commits, clear messages**: `module: what changed` - for example `cpu_memory: add per-core usage`.
6. **Open a Pull Request** on GitHub from your branch into `main`. The team lead reviews and merges it.
7. **Do not commit** the `logs/` folder, `__pycache__`, or passwords. `.gitignore` already covers the first two.

## If Git complains

* **"Your local changes would be overwritten"** - `git stash`, then `git pull`, then `git stash pop`.
* **Merge conflict** - open the file, look for `<<<<<<<`, keep the correct lines, delete the markers, then `git add` and `git commit`. Ask the team lead if unsure.
* **You committed on `main` by mistake** - tell the team lead *before* pushing.

## Team lead checklist (Amna)

- [ ] Merge Pull Requests only when tests pass and the author can explain the change
- [ ] After each merge, run `python3 -m unittest discover -s tests` and the menu once
- [ ] Keep `README.md` current
- [ ] Week 5: integration; week 6: tag the final version (`git tag v1.0`)
