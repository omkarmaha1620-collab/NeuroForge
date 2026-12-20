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
