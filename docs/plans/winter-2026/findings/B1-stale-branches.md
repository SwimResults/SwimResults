# B1: stale branches

Done 2026-12-25: 85 remote branches deleted, on the owner's instruction. 81 were fully merged. The other four were not;
they can be restored with `git push origin <commit>:refs/heads/<branch>` as long as the commit still exists in a clone or
on GitHub:

| Repo | Branch | Last commit |
|---|---|---|
| server/user-service | `feature/roles` | `768bf869142ee0b137c79626e5bc03406b01c769` |
| client/WebApplication | `feature/ssr` | `d5731e0fb02783dc1d25007befb62b35f44bf7c3` |
| client/iosApplication | `feature/background-colour` | `4c9c19ceb6cb4bcf2d0996d7c9faa3b91d45dd49` |
| client/iosApplication | `feature/split-view` | `b0742bc507ff9bc897312632d4aaf71b0adf8ac0` |

Kept: AndroidApplication `feature/swimresults-api`. It was listed as merged, but its last commit (`045ce9c`, upgrade of
Gradle and the Android Gradle plugin) is not on `develop`. The owner decides; it may be useful for U6.
