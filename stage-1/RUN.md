# Exposure, Stage 1

From this directory with Docker running, build and start the API. Use curl 7.71 or later for the readiness check. In Windows PowerShell use `curl.exe` for curl commands. Docker can open the mapped port before journal replay finishes, so the health checks retry connection errors and empty replies for up to 60 seconds.

```sh
docker build -t exposure-stage-1 .
docker run --name exposure-stage-1 -d --cpus=2 --memory=3g -e PORT=8080 -p 127.0.0.1:8080:8080 exposure-stage-1
curl --silent --show-error --fail --retry 60 --retry-all-errors --retry-delay 1 --retry-max-time 60 --max-time 1 http://127.0.0.1:8080/health
```

The successful readiness check prints `{"status":"ok"}` and exits with status 0. Curl may show transient error 52 while it retries. The service listens on the supplied PORT. Only the base image needs to be downloaded. No packages, credentials or network access are needed at startup. Keep this test API on a trusted network because the test endpoints can access all state.

Start with a reset. For example, from a POSIX shell run

```sh
curl -i http://127.0.0.1:8080/_test/reset -H 'Content-Type: application/json' -d '{"teams":[{"team_id":"t","token":"team1"}],"deployments":[{"team_id":"t","deployment_id":"d","criticality":3,"windows":[1]}],"feed_token":"feed1","scanner_token":"scan1","ops_token":"ops1"}'
curl http://127.0.0.1:8080/summary -H 'Authorization: Bearer ops1'
```

Successful reset returns 204. A new fleet starts on day 0 with all counts zero. Send an Idempotency-Key with every authenticated write. To rotate a token use either `"role":"feed"`, `"role":"scanner"` or a `team_id`, alongside `token` and `day`.

The SQLite journal lives at `/data/exposure.sqlite`. Restart the same container to retain its data. Removing the container discards the writable layer. The process opens the listener after replay. Test exports include credentials and request history and should be handled as sensitive data.

## Verification

With Python 3.13 or later on the host, use a disposable instance on port 8080. The planner and journal tests run locally. The API and load tests reset all service state.

```sh
python test_planner.py
python test_journal.py
python test_api.py
python load_check.py --dense
docker restart --timeout 0 exposure-stage-1
curl --silent --show-error --fail --retry 60 --retry-all-errors --retry-delay 1 --retry-max-time 60 --max-time 1 http://127.0.0.1:8080/health
python load_check.py --verify
```

For a fully isolated check, start an additional container without port mappings. Run these commands from a POSIX shell. On PowerShell replace input redirection with `Get-Content -Raw test_api.py | docker exec -i exposure-offline python -` and similarly for the other script.

```sh
docker run -d --name exposure-offline --network none --cpus=2 --memory=3g -e PORT=8431 exposure-stage-1
docker exec -i exposure-offline python - --health < load_check.py
docker exec -i exposure-offline python - < test_api.py
docker exec -i exposure-offline python - --dense < load_check.py
```
