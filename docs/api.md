# API guide

See [OpenAPI](openapi.json) for request schemas. The running server serves Swagger UI at /api/docs. Send X-NeuroForge with value 1 on writes, including login and registration. Retain the session cookie. Errors carry a detail field. A stale revision or busy project returns 409. Validation failures return 422.

~~~sh
curl -c cookies.txt -H 'X-NeuroForge: 1' -X POST http://127.0.0.1:3000/api/auth/guest
curl -b cookies.txt -H 'X-NeuroForge: 1' -X POST http://127.0.0.1:3000/api/projects/sample
~~~

Set PID to the returned id. Use the current revision from the project response.

~~~sh
curl -b cookies.txt -H 'X-NeuroForge: 1' -H 'Content-Type: application/json' -d '{"action":"test","revision":1}' http://127.0.0.1:3000/api/projects/$PID/workflows
curl -N -b cookies.txt http://127.0.0.1:3000/api/projects/$PID/events
curl -b cookies.txt http://127.0.0.1:3000/api/projects/$PID
~~~

A workflow returns HTTP 202 and an id. SSE signals changes. Fetch project details or GET /api/projects/{pid}/runs/{rid} to read logs, results and agent tasks. POST /cancel relative to the project to request cancellation. GET /export returns a ZIP. POST /api/projects/import accepts a multipart file field. Protect cookie files and discard them after logging out.

## Interactive runs

Send {"action":"run","revision":2,"attendance":[35,50]} to call the attendance function with 35 attended out of 50 total. Substitute the current revision. For standard scripts use {"action":"run","revision":2,"interactive":true}. Optional stdin accepts a string of up to 4096 characters. POST {"text":"Ada"} to /api/projects/{pid}/runs/{rid}/input to deliver a line of up to 1024 characters to an active interactive run. Wait for the next prompt before sending more. Pending input is cleared after the workflow. Output remains in the execution log.
