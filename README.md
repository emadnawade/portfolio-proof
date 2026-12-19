# Test files and pass-mark notes

These are the test files and pass-mark notes behind some projects in Emad Nawade's portfolio. They are published so you can read what was checked, including what failed.

**Read this first**

- These are only the tests. The main programs they test are private, so most tests **cannot run from this repository alone**.
- Most code in these projects was written with AI assistance (Claude), to the author's specifications. The pass marks, test design and corrections are the author's.
- A passing test means the software model did what the author wrote down. Nothing here has been built in hardware or reviewed by an outside expert.
- Failures are kept on purpose. See `wapsi/RESULT_heldout*.md` and the notes in each folder.

| Folder | What it covers | Files |
|---|---|---|
| `seacradle/` | Sea-held water bag: desk test against marks written first, and the cost model | 2 Python files |
| `wapsi/` | Flood-escape planner: pass marks written first, results, and held-out tests (one failed) | JavaScript tests plus `PASSMARK_*` and `RESULT_*` notes |
| `tinkerstead/` | Tinkerstead server tests: billing, privacy, money, rooms, quests and more | 49 Python files (about 500 test functions) and `js/` (30 files, about 200 tests) |

Test values such as `rzp_test_x` and `owner-key-used-only-in-tests` are made-up fixtures, not real keys or accounts.
