# scripts/

No scripts are published yet. Device-modifying scripts are **forbidden** until approved (see AGENTS.md).

Read-only data collection commands are listed in `docs/hardware-audit.md` §8. Store output outside the repo.

## Privacy check before every commit

```sh
git diff --cached | grep -nEi \
  '\b[0-9]{15}\b|imei|meid|serialno|serial_number|([0-9a-f]{2}:){5}[0-9a-f]{2}|BEGIN .*PRIVATE KEY|/home/[a-z]' \
  && echo "REVIEW THE MATCHES ABOVE BEFORE COMMITTING"
```

Also check that the device's actual serial string doesn't appear anywhere: `git grep -n "<serial>"`, run locally
without saving the serial in any file.
